# Changelog

## Version 0.8.0

- Hooks give advice by default and report new warnings and errors on edited
  lines once. They show up to five findings and a count. Read-only calls
  stay silent. Blocking mode allows one Stop correction per turn for new errors.
- Source checks require Vale 3.27 or later and a separate grammar installation.
  Run `python3 plugins/vale/scripts/setup_grammars.py` from a checkout.
  Missing grammars skip affected files with one hint per session.
- Bundled hooks use fewer rules for comments, recognize developer terms,
  and ignore technical literals and command headings. Explicit file audits
  retain the full configured rules.
- Personal and project settings control mode, severity, paths, source checks,
  vocabulary, and report size. Project Vale rules take precedence.
