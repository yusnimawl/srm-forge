// Fixed-speed, four-circuit local magnetic replay. The existing SIL bridge owns
// the carrier, edge qualification and delays. The current command is never a clamp.
extern "C" {
#include "srm_sim.h"
}
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <stdexcept>
#include <vector>

using V = std::array<double,4>;
using Mat = std::array<V,4>;
constexpr double pi = 3.141592653589793;
constexpr int Q=4;
double dot(const V& a,const V& b){
    double s=0;
    for(int j=0;j<Q;++j) s+=a[j]*b[j];
    return s;
}
struct State {
    V psi;
    Mat jac;
    double coenergy;
};
struct Tables {
    int n,m;
    double di;
    std::vector<double> x;
    // Each row stores single-phase flux, its integral, w, b, and symmetric M.
    // psi = w*psi_map + b + M*i, b = G - M*I_reference.
    State eval(double pitch, const V& i) const {
        State s{};
        double r=(pitch-floor(pitch))*n;
        int k=int(r);
        double f=r-k;
        auto get=[&](int row,int col){
            int stride=2*m+24;
            return (1-f)*x[(row%n)*stride+col]+f*x[((row+1)%n)*stride+col];
        };
        for(int j=0;j<Q;++j){
            if(!std::isfinite(i[j]) || i[j]<0 || i[j]>(m-1)*di) throw std::runtime_error("current outside map");
            int row=k+n-j*n/Q, l=std::min(m-2,int(i[j]/di));
            double w=get(k,2*m+j), b=get(k,2*m+4+j);
            double a=get(row,l), slope=(get(row,l+1)-a)/di;
            double h=i[j]-l*di, psi=a+h*slope;
            double area=get(row,m+l)+0.5*h*(a+psi);
            for(int u=0;u<Q;++u) s.jac[j][u]=get(k,2*m+8+4*j+u);
            double cross=dot(s.jac[j],i);
            s.psi[j]=w*psi+b+cross;
            s.coenergy+=w*area+(b+0.5*cross)*i[j];
            s.jac[j][j]+=w*slope;
        }
        return s;
    }
};

// Projected Newton on the diode complementarity problem. An open phase
// keeps its induced flux. It conducts again when the path becomes forward biased.
State advance(const Tables &tab,double pos,const State& prev,V& amps,V volts,double dt,double resistance){
    V start=amps, target{};
    for(int j=0;j<Q;++j) target[j]=prev.psi[j]+dt*(volts[j]-0.5*resistance*start[j]);
    for(int iter=0;iter<24;++iter){
        auto end=tab.eval(pos,amps);
        Mat a=end.jac;
        V b{};
        double err=0;
        for(int j=0;j<Q;++j){
            b[j]=target[j]-end.psi[j]-0.5*resistance*dt*amps[j];
            a[j][j]+=0.5*resistance*dt;
            if(amps[j]==0 && b[j]<=0){
                a[j]={}; a[j][j]=1; b[j]=0;
            }
            err=std::max(err,std::abs(b[j]));
        }
        if(err<1e-12) return end;
        for(int j=0;j<Q;++j){
            if(a[j][j]<=1e-10) throw std::runtime_error("non-positive incremental response");
            for(int u=j+1;u<Q;++u){
                double z=a[u][j]/a[j][j];
                for(int v=j+1;v<Q;++v) a[u][v]-=z*a[j][v];
                b[u]-=z*b[j];
            }
        }
        for(int j=3;j>=0;--j){
            for(int v=j+1;v<Q;++v) b[j]-=a[j][v]*b[v];
            b[j]/=a[j][j];
            amps[j]=std::max(0.0,amps[j]+b[j]);
        }
    }
    throw std::runtime_error("joint current failed to converge");
}

struct Command {double due; V duty;};
struct Row {
    double t,em,energy;
    V amps,psi,volts,adc,duty,cmd,gates;
};
static_assert(sizeof(Row)==31*sizeof(double));

int main(){
    try {
        double cfg[25];
        if(fread(cfg,sizeof(double),25,stdin)!=25) return 2;
        auto [nt,mi,di,rpm,bus,R,on,off,ref,kp,ki,pwm,adc,isr,dt,offset,latency,rise,fall,drop,diode,
              counts,quant,tau,periods]=cfg;
        Tables map{int(nt),int(mi),di,{}};
        map.x.resize(map.n*(2*map.m+24));
        if(fread(map.x.data(),sizeof(double),map.x.size(),stdin)!=map.x.size()) return 2;
        srm_sim_config_t c{};
        c.dt=dt; c.v_switch=drop; c.v_diode=diode; c.n_phases=Q; c.pwm_hz=pwm;
        c.turn_on_delay=rise; c.turn_off_delay=fall; c.controller_clock=1; c.bus_voltage=bus;
        srm_conv_t conv{};
        srm_conv_init(&conv,&c);
        V i{},filtered{},samples{},integrator{},duty{-1,-1,-1,-1};
        double hz=rpm/10, shift=offset/pwm;
        double next_adc=(0.5-offset+ceil(offset-0.5))/adc;
        double next_isr=(0.5-offset+ceil(offset-0.5))/isr;
        std::deque<Command> pending;
        auto state=map.eval(0,i);
        for(long n=0; n<ceil(periods/(dt*hz)); ++n){
            double t=n*dt;
            double tick=t+dt*(0.5+1e-8);
            if(next_adc<=tick){
                for(int j=0;j<Q;++j){
                    if(filtered[j] > 1.25*(map.m-1)*di) throw std::runtime_error("ADC overrange");
                    samples[j]=quant>0?std::round(filtered[j]/quant)*quant:filtered[j];
                }
                next_adc+=1/adc;
            }
            if(next_isr<=tick){
                double turns=t*rpm/60;
                if(counts>0) turns=floor(turns*counts)/counts;
                Command command{t+latency,{}};
                for(int j=0;j<Q;++j){
                    double local=turns*6-j*0.25;
                    double theta=(local-floor(local))*60;
                    if(theta<on || theta>=off){
                        integrator[j]=0; command.duty[j]=-1;
                    }else{
                        double e=ref-samples[j],raw=kp*e+integrator[j];
                        if(!((raw>=bus && e>0)||(raw<=0 && e<0)))
                            integrator[j]=std::clamp(integrator[j]+ki*e/isr,0.,bus);
                        command.duty[j]=std::clamp((kp*e+integrator[j])/bus,0.,1.);
                    }
                }
                pending.push_back(command);
                next_isr+=1/isr;
            }
            while(!pending.empty() && pending.front().due<=tick){
                duty=pending.front().duty; pending.pop_front();
                for(int j=0;j<Q;++j){
                    if(duty[j]<0) srm_conv_set_direct(&conv,j,0,0);
                    else srm_conv_set_pwm(&conv,j,duty[j],1);
                }
            }
            srm_conv_step(&conv,t+shift);
            V paths{},cmd{},gates{};
            for(int j=0;j<Q;++j){
                auto &g=conv.ph[j];
                gates[j]=2*g.u_eff+g.l_eff;
                double ph=fmod((t+shift)*pwm,1.);
                cmd[j]=duty[j]<0?0:1+2*(duty[j]>=1 || (duty[j]>0 && 2*std::min(ph,1-ph)>1-duty[j]));
                // Positive-current candidate. advance determines whether the path actually conducts.
                paths[j]=srm_conv_voltage(&conv,j,1.);
            }
            V old=i;
            auto next=advance(map,(n+1)*dt*hz,state,i,paths,dt,R);
            // Differentiate coenergy at fixed current, averaging left and right endpoints.
            double mech=0.5*((map.eval((n+1)*dt*hz,old).coenergy-state.coenergy)
                           +(next.coenergy-map.eval(t*hz,i).coenergy))/dt;
            Row row{t,mech,dot(old,state.psi)-state.coenergy,old,state.psi,paths,samples,duty,cmd,gates};
            if(fwrite(&row,sizeof row,1,stdout)!=1) return 3;
            for(int j=0;j<Q;++j) filtered[j]+=(tau>0?-expm1(-dt/tau):1.)*(i[j]-filtered[j]);
            state=next;
        }
        return 0;
    }catch(const std::exception &e){fprintf(stderr,"%s\n",e.what());return 4;}
}
