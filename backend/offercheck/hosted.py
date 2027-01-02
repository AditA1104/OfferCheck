"""Hosted rules with an optional, explicitly configured research pilot."""
import os
import re
import sqlite3
import time

from .api import create_app
from .pilot import configure
from .usage import Limits


def create():
    host=os.environ.get("RENDER_EXTERNAL_HOSTNAME","")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,61}[a-z0-9]\.onrender\.com",host):
        raise ValueError("Expected the Render service hostname")
    pilot=configure(os.environ)
    reason="configuration"
    if os.environ.get("HOSTED_RESEARCH")=="check":
        # Startup only. Never expose pilot endpoints or require a provider key in check mode.
        reason="setup"
        if pilot:
            try:
                pilot.anonymous()[0].status()
                reason="database_checked"
            except sqlite3.Error:
                reason="ledger_persistence"
        pilot=None
    elif os.environ.get("HOSTED_RESEARCH")=="on":
        reason="billing" if os.environ.get("FREE_ONLY_CONFIRMED")!="yes" else "setup"
        cutoff=os.environ.get("CREDITS_EXPIRE_AT","")
        if reason=="setup" and re.fullmatch(r"[0-9]{1,12}",cutoff) and int(cutoff)<=time.time():
            reason="expired"
    return create_app(hosted_host=host,pilot=pilot,limits=Limits(concurrency=3),
                      pilot_reason="access" if pilot else reason)


def public_page(html, pilot=False):
    # Apply public copy before first paint, including when JavaScript fails.
    html=html.replace('<html lang="en">','<html lang="en" data-hosted="true">')
    html=html.replace('name="referrer" content="no-referrer"', 'name="referrer" content="same-origin"')
    html=html.replace("Details fill in as you paste. Check and correct them here.",
                      "Select Extract details after redacting, or enter public details manually.")
    html=html.replace("Paste email","Paste redacted text")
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
    html=html.replace('<form id="details"', '''<div class="nextAction" role="note">Hosted analysis · Text is sent to this server only when you select Extract details or submit for analysis. Remove names, email addresses, IDs, payment details and private links before pasting. No external research.</div>
  <form id="details"''')
    html=re.sub(r'Paste the entire email.*?</p>',
                'Paste redacted English text. Review the extracted details and select Analyze text. The server checks warning signs without contacting providers.</p>',html)
    html=re.sub(r'Local-only results have limited coverage.*?</p>',
                'Verify the sender and public claims independently.</p>',html)
    html=html.replace("The message, file, sender, reference and personal location stay local.",
                      "Redacted text is processed on this server. Sender, reference and message body are excluded from provider requests.")
    html=html.replace("Analyze locally","Use rules only")
    html=html.replace("Approve only with sufficient free credits and paid overages disabled.",
                      "Approving starts one investigation against the hosted allowance.")
    if pilot:
        html=html.replace("Hosted analysis uses deterministic rules.","Rules for everyone, optional live research.")
        html=html.replace("Public research is disabled here. The separate local edition supports these Produck integrations.",
                          "Try a limited public investigation through Produck when available. Review the public terms before any search.")
        html=html.replace("or forward them to research providers.","or forward full messages. Approved public search terms can go to providers. A first-party cookie tracks trial access.")
        html=html.replace("No external research.","Only approved public terms may be researched.")
        html=html.replace("No. Fictional examples and pasted text use the same rules.",
                          "Only with approval. Fictional examples can use your trial.")
        html=html.replace("select Analyze text. The server checks warning signs without contacting providers.",
                          "choose rules only or review the public search terms if research is available.")
    return html
