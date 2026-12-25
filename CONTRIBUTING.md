# Contributing

Use Python 3.10+ and Node.js for development. Run
`PYTHONPATH=src python3 -m unittest discover -s tests -v`; see the
[development guide](wiki/Development.md) for the remaining CI commands.
No Python packages are needed to run tests from a checkout.

For scoring changes, include a reproducible hand, board, or contract and cite
the scoring law or convention. Keep the Python and browser calculations in
agreement and add parity coverage. For UI changes, describe the keyboard path
and check print or dark mode when affected. For plugin changes, note whether
you tested on Omarchy and include the Omarchy version. Never commit real session
data or partnership information.
