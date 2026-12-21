import type { components } from "@/api/schema"

type Point = components["schemas"]["ShapePoint"]

/** At imposed current the 2D field is unchanged along the stack. Mass and DC loss include fixed end turns. */
export function atTorque(options: Point[], torque: number, od: number): Point | undefined {
  const a = options[0], b = options.at(-1)
  if (!a || !b || !(od>0)) return
  if (options.length === 1 && torque === a.torque_nm) return a
  if (!(b.torque_nm>a.torque_nm) || torque<a.torque_nm || torque>b.torque_nm) return
  const f = (torque-a.torque_nm)/(b.torque_nm-a.torque_nm)
  const interp = (x:number,y:number) => x+f*(y-x)
  const stack_mm = interp(a.stack_mm,b.stack_mm)
  const dc_w = interp(a.dc_w,b.dc_w), iron_w = interp(a.iron_w,b.iron_w)
  return {...a, torque_nm:torque, stack_mm, dc_w, iron_w, heat_flux:1000*(dc_w+iron_w)/(Math.PI*od*stack_mm),
          mass_kg:interp(a.mass_kg,b.mass_kg), flux_wb:interp(a.flux_wb,b.flux_wb)}
}

/** Compare only the matched set. A larger safety factor or saliency ratio is preferable. */
export function paretoAtTorque(options: Point[]): Point[] {
  const costs = (p: Point) => [p.mass_kg,p.dc_w,p.iron_w,p.ripple,p.heat_flux,-p.saliency,-p.stress_factor]
  return options.map(p => {
    const v = costs(p)
    const dominated = options.some(q => !q.excluded.length && costs(q).every((x,j)=>x<=v[j]) && costs(q).some((x,j)=>x<v[j]))
    return {...p, front:!p.excluded.length && !dominated}
  })
}

/** Same four objectives as the offline evolutionary search, across every solved generation. */
export function searchFront(options: Point[]) {
  const costs = (p: Point) => [p.mass_kg, p.dc_w+p.iron_w, p.ripple, -p.saliency]
  return options.map(p => {
    const a = costs(p)
    return !p.excluded.length && !options.some(q => {
      const b = costs(q)
      return !q.excluded.length && b.every((v,i)=>v<=a[i]) && b.some((v,i)=>v<a[i])
    })
  })
}
