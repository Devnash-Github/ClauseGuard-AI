export default function StatCard({ label, value, icon: Icon }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex items-center justify-between gap-2 text-slate-500">
        <h3 className="text-sm font-medium">{label}</h3>
        {Icon && <Icon className="size-4.5 shrink-0" aria-hidden="true" />}
      </div>
      <p className="mt-2 text-3xl font-semibold">{value}</p>
    </div>
  )
}
