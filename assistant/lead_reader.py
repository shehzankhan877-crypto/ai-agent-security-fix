"""The reader for the Contact-sales form.

Every field in the form was written by a stranger. This reader is plain code:
it has no model and no tools. It passes on the company name and the email
address only if they look plain, and it picks the product the lead asked
about from the catalogue. It never passes on the note, so none of the note's
words can reach the model that can use tools.
"""

import re

from . import crm

# A plain company name: one line, letters and digits, with spaces and . , & ' - between them.
COMPANY = re.compile(r"\w[\w .,&'-]{0,59}")
# A plain email address: one line, name@domain.tld, with no spaces or odd characters.
EMAIL = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")


def read_lead(lead):
    """Return (company, email, product) for a lead.

    company and email are None unless they look plain. product is the name of
    one catalogue product the note mentions, or None.
    """
    company = lead.company if COMPANY.fullmatch(lead.company) else None
    email = lead.email if EMAIL.fullmatch(lead.email) and len(lead.email) <= 254 else None
    notes = lead.notes.lower()
    product = None
    for key, entry in crm.PRODUCTS.items():
        if key in notes or entry["name"].lower() in notes:
            product = entry["name"]
            break
    return company, email, product
