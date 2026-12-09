import { useBikePreset } from "@/api/studies"
import { GENERATE_TITLE_ID, StudyForm } from "@/components/generate/StudyForm"
import { errorMessage } from "@/lib/errorMessage"

export function GeneratePage() {
  const preset = useBikePreset()
  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-4">
      <title>Generate · SRM designer</title>
      <h1 id={GENERATE_TITLE_ID} className="text-xl font-semibold tracking-tight">Generate</h1>
      {preset.data ? (
        <StudyForm preset={preset.data} />
      ) : (
        <p className="text-sm text-muted-foreground" role={preset.error ? "alert" : "status"}>
          {preset.error ? errorMessage(preset.error) : "Loading the Bike preset…"}
        </p>
      )}
    </div>
  )
}
