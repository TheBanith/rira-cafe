# Contributing

1. Create a branch from `main`.
2. Make the smallest change that solves the problem.
3. Run the local checks:
   - `python -m compileall -q main.py database.py sync_prices.py`
   - `node --check static/app.js`
   - `bash -n install.sh update.sh`
4. Open a pull request describing what changed and how you verified it.

Do not commit secrets, runtime databases, venvs, or backups.
