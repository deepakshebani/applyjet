#!/usr/bin/env bash
# One-time setup for ApplyJet (cloud session on Ubuntu, or any Linux/macOS shell). Safe to re-run.
#   bash setup.sh              required Python packages + LibreOffice (page count gate)
#   bash setup.sh --example    also the made-up person of profile.example/ as profile/, to look around (only when there is no profile/ yet)
#   bash setup.sh --browser    also Playwright + Chromium for `applyjet apply` (form filler)
# Then: python tools/applyjet.py doctor
set -e
cd "$(dirname "$0")"
mkdir -p jobs resumes resumes_md reports data/confirmations tmp
# the profile of the person who looks for work: a folder of your own, never overwritten here
if [ ! -e profile/candidate.json ]; then
  mkdir -p profile
  if [[ " $* " == *" --example "* ]]; then
    cp profile.example/candidate.json profile.example/facts.md profile.example/projects_certs.md profile/
    cp -n profile.example/papers/jd_*.txt jobs/ && cp -n profile.example/papers/[!j]*.md resumes_md/
    echo "profile/ is the made-up Alex Morgan. For your own: delete the folder profile/ and run bash setup.sh"
  else
    cp profile.template/candidate.json profile.template/facts.md profile.template/projects_certs.md profile/
    echo "profile/ is new and empty: fill in candidate.json and facts.md (profile.template/README.md)"
  fi
fi
# install into the same interpreter that `python` runs
python -m pip install -q -r requirements.txt >/dev/null 2>&1 || python3 -m pip install -q -r requirements.txt >/dev/null 2>&1 || \
  echo "Python packages could not be installed. Check the internet, or make an environment of your own (python -m venv .venv, then switch it on) and run bash setup.sh again. What is missing is in the list below."
# tools/pagecount.py knows where LibreOffice is on Windows, Mac and Linux, also when it is not on the path
office() { for py in python python3; do "$py" -c "import sys; sys.path.insert(0, 'tools'); import pagecount; sys.exit(not pagecount.office())" >/dev/null 2>&1 && return 0; done; return 1; }
if ! office; then
  if command -v apt-get >/dev/null 2>&1; then
    root=""; [ "$(id -u)" = 0 ] || root="sudo"
    $root apt-get update -qq && $root apt-get install -y -qq libreoffice-writer fonts-crosextra-carlito || true
  fi
  office || echo "LibreOffice not installed (on a Mac or Windows get it from libreoffice.org): the check of 2 pages cannot run here (applyjet gates then says SKIP for 'pages' and does not pass)"
fi
if [[ " $* " == *" --browser "* ]]; then
  python -m pip install -q "playwright>=1.45" && (python -m playwright install --with-deps chromium || python -m playwright install chromium) || \
  echo "Playwright not installed: fill application forms by hand or with your own browser tool"
fi
python -c "import docx, pypdf, requests; print('setup done')" 2>/dev/null || echo "setup is not complete yet: see the lines with FAIL"
python tools/applyjet.py doctor || true
