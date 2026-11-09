"""HRFlow Operations: monthly operations, resolution cases, Bridge transformations and closing packages.

Everything here is local. Imported originals are never modified: decisions and proposed corrections
are stored as operational state (SQLite in the user's profile) and applied only to new output files.
A decision recorded here is a *locally recorded review decision*; it is not an authenticated
approval and never a payment instruction.
"""
