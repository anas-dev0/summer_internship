export function Logo({ size = "md" }: { size?: "sm" | "md" | "lg" }) {
  const box = {
    sm: "h-8 w-8 rounded-lg text-sm",
    md: "h-10 w-10 rounded-xl text-base",
    lg: "h-14 w-14 rounded-2xl text-2xl shadow-lg shadow-cyan-500/20",
  }[size];
  return (
    <div
      className={`flex shrink-0 items-center justify-center bg-gradient-to-br from-cyan-500 to-indigo-600 font-bold text-white ${box}`}
      aria-hidden
    >
      K
    </div>
  );
}
