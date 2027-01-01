"""Public rules-only factory. No model, provider client, credentials or usage store."""
import os
import re

from .api import create_app
from .usage import Limits


def create():
    host=os.environ.get("RENDER_EXTERNAL_HOSTNAME","")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,61}[a-z0-9]\.onrender\.com",host):
        raise ValueError("Expected the Render service hostname")
    return create_app(hosted_host=host, limits=Limits(concurrency=3))


def public_page(html):
    # Apply public copy before first paint, including when JavaScript fails.
    html=html.replace('<html lang="en">','<html lang="en" data-hosted="true">')
    html=html.replace('id="image"','id="image" hidden')
    html=html.replace('Paste the full recruitment email here…','Paste redacted text here…')
    html=html.replace('Paste an email, enter details or import a supported file locally.',
                      'Paste redacted text or enter public details.')
    html=html.replace('Approve public search terms before a live investigation.',
                      'Review the role, program and requests detected by the rules.')
    html=html.replace('Public research powered by Produck.', 'Hosted analysis uses deterministic rules.')
    html=html.replace('Approve public search terms before OfferCheck uses Produck. Without a connection, you can still check the message locally.',
                      'Public research is disabled here. The separate local edition supports these Produck integrations.')
    html=html.replace('Your original message stays local.', 'Remove personal details before pasting.')
    html=re.sub(r'The local app processes files.*?</p>',
                'Text is sent to this Render server for analysis. The app does not save submissions or forward them to research providers. Use the local edition for private correspondence.</p>',html)
    html=re.sub(r'A public role or program can still.*?</p>',
                'Leave the organization blank. Message checks still run.</p>',html)
    html=re.sub(r'Examples are fictional.*?</p>',
                'No. Fictional examples and pasted text use the same rules.</p>',html)
    html=re.sub(r'<div class="privacy">.*?</div></div>','',html)
    html=html.replace('<form id="details"', '''<div class="nextAction" role="note">Hosted analysis · Text is sent to this server as you type. Remove names, email addresses, IDs, payment details and private links before pasting. No external research.</div>
  <form id="details"''')
    html=re.sub(r'Paste the entire email.*?</p>',
                'Paste redacted English text. Review the extracted details and select Analyze text. The server checks warning signs without contacting providers.</p>',html)
    html=re.sub(r'Local-only results have limited coverage.*?</p>',
                'Verify the sender and public claims independently.</p>',html)
    return html
