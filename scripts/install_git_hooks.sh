#!/bin/sh
# Installs git hooks that run the data/secret guard:
#   pre-commit: staged paths + content
#   pre-push:   every path ever committed on any ref (catches anything that slipped past)
# Both use scripts/pyrun.sh, which finds the venv Python on Windows, macOS and Linux.
set -e
if [ ! -d .git ]; then
  echo "No .git folder yet: run 'git init' first, then re-run this script."
  exit 0
fi
cat > .git/hooks/pre-commit <<'EOF'
#!/bin/sh
exec sh scripts/pyrun.sh scripts/guard_no_data.py --staged
EOF
cat > .git/hooks/pre-push <<'EOF'
#!/bin/sh
exec sh scripts/pyrun.sh scripts/guard_no_data.py --history
EOF
chmod +x .git/hooks/pre-commit .git/hooks/pre-push
echo "Installed .git/hooks/pre-commit and .git/hooks/pre-push"
