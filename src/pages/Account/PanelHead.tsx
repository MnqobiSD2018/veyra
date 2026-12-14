export function PanelHead({ title, text }: { title: string; text?: string }) {
  return <header className="mb-7 lg:mb-9"><h2 className="display text-[clamp(1.9rem,3.4vw,2.9rem)]">{title}</h2>{text && <p className="mt-2 max-w-xl text-soft">{text}</p>}</header>;
}
