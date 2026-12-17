"""The content the storefront shipped with, so the site looks the same until VEYRA's team changes it."""

from django.db import migrations

SEED = {'pages': [{'slug': 'about',
            'title': 'About VEYRA',
            'intro': 'A modern fashion marketplace for people who would rather own fewer, better things.',
            'position': 0,
            'layout': 'sections',
            'sections': [{'heading': 'What we do',
                          'text': 'VEYRA brings together clothing, footwear, watches, bags and accessories from labels that '
                                  'share a point of view: confident shapes, honest materials and nothing shouting for '
                                  'attention.'},
                         {'heading': 'How we choose',
                          'text': 'Every piece has to earn its place next to the others. If it only works with one outfit or for '
                                  'one season, it does not make the edit.'},
                         {'heading': 'Where we are',
                          'text': 'VEYRA is designed for customers in Zimbabwe, with nationwide delivery, local payment options '
                                  'and prices in US dollars.'}],
            'contact_form': False,
            'photo': '1690222552144-90e0c9fbc10c',
            'photo_alt': 'Three models in pastel tailoring in an open field'},
           {'slug': 'contact',
            'title': 'Contact',
            'intro': 'Questions about an order, a size or a piece you can’t find? Write to us.',
            'position': 1,
            'layout': 'sections',
            'sections': [{'heading': 'Before you write',
                          'text': 'If it is about an order, include the order number that starts with VY so we can find it '
                                  'straight away.'}],
            'contact_form': True,
            'photo': '',
            'photo_alt': ''},
           {'slug': 'support',
            'title': 'Customer Support',
            'intro': 'Most answers are a click away. If yours isn’t, send us a message.',
            'position': 2,
            'layout': 'faqs',
            'sections': [],
            'contact_form': True,
            'photo': '',
            'photo_alt': ''},
           {'slug': 'faqs',
            'title': 'FAQs',
            'intro': 'The things people ask most.',
            'position': 3,
            'layout': 'faqs',
            'sections': [],
            'contact_form': False,
            'photo': '',
            'photo_alt': ''},
           {'slug': 'shipping',
            'title': 'Shipping Information',
            'intro': 'Three ways to get your order, anywhere in Zimbabwe.',
            'position': 4,
            'layout': 'sections',
            'sections': [{'heading': 'Nationwide courier',
                          'text': '$8, or free on orders over $150. Arrives in 2 to 4 working days.'},
                         {'heading': 'Harare next day',
                          'text': '$5 for Harare and Chitungwiza. Order before 2 pm and it arrives the next working day.'},
                         {'heading': 'Collection point',
                          'text': 'Free. We message you when your order is ready, usually within 2 to 3 working days. Bring your '
                                  'order number and ID.'}],
            'contact_form': False,
            'photo': '',
            'photo_alt': ''},
           {'slug': 'returns',
            'title': 'Returns and Refunds',
            'intro': 'Changed your mind? You have 14 days.',
            'position': 5,
            'layout': 'sections',
            'sections': [{'heading': 'What you can return',
                          'text': 'Unworn, unwashed pieces with their tags attached. Earrings can only be returned if faulty, '
                                  'for hygiene reasons.'},
                         {'heading': 'How to return',
                          'text': 'Contact us with your order number, then hand the parcel to the courier or drop it at a '
                                  'collection point.'},
                         {'heading': 'When you are refunded',
                          'text': 'Within 5 working days of the return reaching us, to the payment method you used.'}],
            'contact_form': False,
            'photo': '',
            'photo_alt': ''},
           {'slug': 'privacy',
            'title': 'Privacy Policy',
            'intro': 'What this prototype does with your information, in plain words.',
            'position': 6,
            'layout': 'sections',
            'sections': [{'heading': 'What is stored',
                          'text': 'Your account, addresses, bag, wishlist and orders are stored securely by VEYRA so you can see '
                                  'them on any device. Recent searches stay in this browser.'},
                         {'heading': 'What is not stored',
                          'text': 'Passwords are stored only as a one-way hash. Card and mobile-wallet details are never '
                                  'requested on this site.'},
                         {'heading': 'Third parties',
                          'text': 'Product photographs load from Unsplash, which receives the usual technical information any '
                                  'image request includes.'},
                         {'heading': 'Deleting your data',
                          'text': 'Use Clear data in your account settings, or clear this site’s storage in your browser.'}],
            'contact_form': False,
            'photo': '',
            'photo_alt': ''},
           {'slug': 'terms',
            'title': 'Terms and Conditions',
            'intro': 'The short version, for a prototype.',
            'position': 7,
            'layout': 'sections',
            'sections': [{'heading': 'A demonstration',
                          'text': 'VEYRA is a frontend prototype. Products, brands, prices and stock levels are samples, and '
                                  'orders placed here are not fulfilled.'},
                         {'heading': 'Payment',
                          'text': 'Orders are paid by bank transfer and go ahead once VEYRA has confirmed the payment. Unpaid '
                                  'orders are cancelled when the payment time runs out.'},
                         {'heading': 'Photography',
                          'text': 'Images are by photographers on Unsplash, used under the Unsplash License.'}],
            'contact_form': False,
            'photo': '',
            'photo_alt': ''}],
 'faqs': [{'topic': 'payments',
           'question': 'Which currency are prices in?',
           'answer': 'All prices are in US dollars, including delivery.',
           'position': 1,
           'on_support_page': False},
          {'topic': 'payments',
           'question': 'Which payment methods will you accept?',
           'answer': 'Bank transfer today: place your order, then pay quoting your payment reference. We hold your pieces while '
                     'you pay. Card and mobile money payments are coming soon.',
           'position': 2,
           'on_support_page': False},
          {'topic': 'delivery',
           'question': 'Do you deliver outside Harare?',
           'answer': 'Yes. Our courier option reaches every city and town in the checkout list, usually within 2 to 4 working '
                     'days.',
           'position': 3,
           'on_support_page': False},
          {'topic': 'sizing',
           'question': 'How do I find my size?',
           'answer': 'Open the size guide on any product page. If you are between sizes, take the larger one.',
           'position': 4,
           'on_support_page': False},
          {'topic': 'account',
           'question': 'Do I need an account to order?',
           'answer': 'No. An account saves your addresses and makes checkout faster, but you can order without one.',
           'position': 5,
           'on_support_page': False},
          {'topic': 'orders',
           'question': 'Will a sold-out piece come back?',
           'answer': 'Sometimes. Save it to your wishlist so it is easy to check.',
           'position': 6,
           'on_support_page': False},
          {'topic': 'orders',
           'question': 'Where is my order?',
           'answer': 'Enter your order number and the email you ordered with on the tracking page to see which stage it has '
                     'reached and when to expect it.',
           'position': 7,
           'on_support_page': True},
          {'topic': 'orders',
           'question': 'Can I change or cancel an order?',
           'answer': 'You can cancel an order yourself until it has been paid, from the order page in your account. After that, '
                     'send us the order number and what you would like to change.',
           'position': 8,
           'on_support_page': True},
          {'topic': 'returns',
           'question': 'Something arrived damaged',
           'answer': 'Send us your order number and a description within 48 hours and we will arrange a replacement or refund.',
           'position': 9,
           'on_support_page': True}],
 'announcements': ['Discover the latest arrivals.', 'Your next favourite look starts here.', 'Explore the VEYRA collection.'],
 'tiles': [{'position': 1, 'title': 'Women', 'link': '/women', 'photo': '1779406167603-d0afe0a4cdd7', 'focus': '50% 30%'},
           {'position': 2, 'title': 'Men', 'link': '/men', 'photo': '1619603364937-8d7af41ef206', 'focus': '50% 22%'},
           {'position': 3, 'title': 'Shoes', 'link': '/shoes', 'photo': '1622760807800-66cf1466fc08', 'focus': ''},
           {'position': 4, 'title': 'Bags', 'link': '/bags', 'photo': '1594633313593-bab3825d0caf', 'focus': '50% 60%'},
           {'position': 5, 'title': 'Watches', 'link': '/watches', 'photo': '1575260279086-4d6bd9efcbeb', 'focus': '50% 65%'},
           {'position': 6, 'title': 'Jewellery', 'link': '/jewellery', 'photo': '1590166223826-12dee1677420', 'focus': '50% 60%'},
           {'position': 7,
            'title': 'Accessories',
            'link': '/accessories',
            'photo': '1619987898371-d26ce1f70b52',
            'focus': '50% 25%'}],
 'hero': {'name': 'Launch',
          'headline': 'FASHION,\nREDEFINED.',
          'subheading': 'Discover pieces that express your style.',
          'photo': '1690222188885-dce937ff2e6a',
          'photo_alt': 'Two models in cream tailoring and slim sunglasses, standing in a golden field',
          'primary_label': 'Shop now',
          'primary_link': '/shop',
          'secondary_label': 'Explore collections',
          'secondary_link': '/collections/the-minimalist'},
 'editorial': {'placement': 'home_editorial',
               'headline': 'THE ART OF\nEVERYDAY STYLE.',
               'text': 'One roll-neck, one good belt, and the confidence to stop there.',
               'photo': '1779406273620-90650f8e1ee4',
               'photo_alt': 'Model in a black roll-neck and trousers with a gold chain belt, reclining against a pale backdrop',
               'link_label': 'Discover the edit',
               'link': '/collections/the-minimalist'}}


def seed(apps, schema_editor):
    get = apps.get_model
    Page, PageVersion, Faq = get("content", "Page"), get("content", "PageVersion"), get("content", "Faq")
    for row in SEED["pages"]:
        p = Page.objects.create(**row)
        PageVersion.objects.create(page=p, version=1, title=p.title, intro=p.intro, sections=p.sections)
    for row in SEED["faqs"]:
        Faq.objects.create(**row)
    for i, text in enumerate(SEED["announcements"]):
        get("content", "Announcement").objects.create(text=text, position=i)
    for row in SEED["tiles"]:
        get("content", "CategoryTile").objects.create(**row)
    get("content", "Hero").objects.create(**SEED["hero"])
    get("content", "Banner").objects.create(**SEED["editorial"])
    get("content", "ContactDetails").objects.create()


def unseed(apps, schema_editor):
    for name in ["PageVersion", "Page", "Faq", "Announcement", "CategoryTile", "Hero", "Banner", "ContactDetails"]:
        apps.get_model("content", name).objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("content", "0001_initial")]
    operations = [migrations.RunPython(seed, unseed)]
