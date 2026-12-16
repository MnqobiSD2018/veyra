export interface InfoSection { heading: string; text: string; faq?: boolean }
export interface InfoPageContent { title: string; intro: string; sections: InfoSection[]; form?: boolean; image?: boolean }

/** Sample copy for the help and company pages. Policies need review before a real launch. */
export const infoPages: Record<string, InfoPageContent> = {
  about: {
    title: 'About VEYRA', image: true, intro: 'A modern fashion marketplace for people who would rather own fewer, better things.',
    sections: [
      { heading: 'What we do', text: 'VEYRA brings together clothing, footwear, watches, bags and accessories from labels that share a point of view: confident shapes, honest materials and nothing shouting for attention.' },
      { heading: 'How we choose', text: 'Every piece has to earn its place next to the others. If it only works with one outfit or for one season, it does not make the edit.' },
      { heading: 'Where we are', text: 'VEYRA is designed for customers in Zimbabwe, with nationwide delivery, local payment options and prices in US dollars.' },
    ],
  },
  contact: {
    title: 'Contact', form: true, intro: 'Questions about an order, a size or a piece you can’t find? Write to us.',
    sections: [{ heading: 'Before you write', text: 'If it is about an order, include the order number that starts with VY so we can find it straight away.' }],
  },
  support: {
    title: 'Customer Support', form: true, intro: 'Most answers are a click away. If yours isn’t, send us a message.',
    sections: [
      { heading: 'Where is my order?', text: 'Enter your order number and the email you ordered with on the tracking page to see which stage it has reached and when to expect it.', faq: true },
      { heading: 'Can I change or cancel an order?', text: 'You can cancel an order yourself until it has been paid, from the order page in your account. After that, send us the order number and what you would like to change.', faq: true },
      { heading: 'Something arrived damaged', text: 'Send us your order number and a description within 48 hours and we will arrange a replacement or refund.', faq: true },
    ],
  },
  faqs: {
    title: 'FAQs', intro: 'The things people ask most.',
    sections: [
      { heading: 'Which currency are prices in?', text: 'All prices are in US dollars, including delivery.', faq: true },
      { heading: 'Which payment methods will you accept?', text: 'Bank transfer today: place your order, then pay quoting your payment reference. We hold your pieces while you pay. Card and mobile money payments are coming soon.', faq: true },
      { heading: 'Do you deliver outside Harare?', text: 'Yes. Our courier option reaches every city and town in the checkout list, usually within 2 to 4 working days.', faq: true },
      { heading: 'How do I find my size?', text: 'Open the size guide on any product page. If you are between sizes, take the larger one.', faq: true },
      { heading: 'Do I need an account to order?', text: 'No. An account saves your addresses and makes checkout faster, but you can order without one.', faq: true },
      { heading: 'Will a sold-out piece come back?', text: 'Sometimes. Save it to your wishlist so it is easy to check.', faq: true },
    ],
  },
  shipping: {
    title: 'Shipping Information', intro: 'Three ways to get your order, anywhere in Zimbabwe.',
    sections: [
      { heading: 'Nationwide courier', text: '$8, or free on orders over $150. Arrives in 2 to 4 working days.' },
      { heading: 'Harare next day', text: '$5 for Harare and Chitungwiza. Order before 2 pm and it arrives the next working day.' },
      { heading: 'Collection point', text: 'Free. We message you when your order is ready, usually within 2 to 3 working days. Bring your order number and ID.' },
    ],
  },
  returns: {
    title: 'Returns and Refunds', intro: 'Changed your mind? You have 14 days.',
    sections: [
      { heading: 'What you can return', text: 'Unworn, unwashed pieces with their tags attached. Earrings can only be returned if faulty, for hygiene reasons.' },
      { heading: 'How to return', text: 'Contact us with your order number, then hand the parcel to the courier or drop it at a collection point.' },
      { heading: 'When you are refunded', text: 'Within 5 working days of the return reaching us, to the payment method you used.' },
    ],
  },
  privacy: {
    title: 'Privacy Policy', intro: 'What this prototype does with your information, in plain words.',
    sections: [
      { heading: 'What is stored', text: 'Your account, addresses, bag, wishlist and orders are stored securely by VEYRA so you can see them on any device. Recent searches stay in this browser.' },
      { heading: 'What is not stored', text: 'Passwords are stored only as a one-way hash. Card and mobile-wallet details are never requested on this site.' },
      { heading: 'Third parties', text: 'Product photographs load from Unsplash, which receives the usual technical information any image request includes.' },
      { heading: 'Deleting your data', text: 'Use Clear data in your account settings, or clear this site’s storage in your browser.' },
    ],
  },
  terms: {
    title: 'Terms and Conditions', intro: 'The short version, for a prototype.',
    sections: [
      { heading: 'A demonstration', text: 'VEYRA is a frontend prototype. Products, brands, prices and stock levels are samples, and orders placed here are not fulfilled.' },
      { heading: 'Payment', text: 'Orders are paid by bank transfer and go ahead once VEYRA has confirmed the payment. Unpaid orders are cancelled when the payment time runs out.' },
      { heading: 'Photography', text: 'Images are by photographers on Unsplash, used under the Unsplash License.' },
    ],
  },
};
