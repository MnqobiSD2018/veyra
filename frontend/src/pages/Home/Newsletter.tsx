import { NewsletterForm } from '@/components/common/NewsletterForm';
import { Reveal } from '@/components/common/Reveal';

export function Newsletter() {
  return (
    <section className="mt-20 bg-beige lg:mt-32">
      <div className="shell grid items-end gap-8 py-16 lg:grid-cols-[1.3fr_1fr] lg:gap-20 lg:py-24">
        <Reveal><h2 className="display max-w-[14ch] text-[clamp(2.2rem,5vw,4.5rem)]">A LITTLE MORE STYLE IN YOUR INBOX.</h2></Reveal>
        <Reveal delay={0.1}>
          <p className="mb-5 max-w-md">New arrivals and early access to the sale. One or two emails a week, and you can leave whenever you like.</p>
          <NewsletterForm source="home" />
        </Reveal>
      </div>
    </section>
  );
}
