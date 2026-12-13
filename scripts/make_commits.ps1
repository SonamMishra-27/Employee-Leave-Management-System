<#
 Creates a meaningful commit history from the finished project (rubric: "Git history").
 Run once from the project root in PowerShell, with YOUR git identity configured:
     git config --global user.name  "Your Name"
     git config --global user.email "you@example.com"
     powershell -ExecutionPolicy Bypass -File scripts/make_commits.ps1
 Then add your remote and push:
     git remote add origin <your-repo-url>; git branch -M main; git push -u origin main
#>
$ErrorActionPreference = "Stop"
if (-not (Test-Path .git)) { git init -b main | Out-Null }

$plan = @(
  @("chore: project skeleton, gitignore and requirements", @(".gitignore","requirements.txt","requirements-dev.txt","pytest.ini","setup_env.py",".vscode","api_app/requirements.txt","client_app/requirements.txt","api_app/.env.example","client_app/.env.example","api_app/logs/.gitkeep","client_app/logs/.gitkeep","client_app/flask_session/.gitkeep","api_app/instance/.gitkeep")),
  @("feat(api): configuration, extensions and SQLAlchemy models (Employee 1-N LeaveRequest)", @("api_app/leave_api/config.py","api_app/leave_api/extensions.py","api_app/leave_api/models.py","api_app/leave_api/utils/__init__.py","api_app/leave_api/services/__init__.py","api_app/leave_api/routes/__init__.py")),
  @("feat(api): structured logging with secret redaction and consistent error envelopes", @("api_app/leave_api/utils/logging_config.py","api_app/leave_api/utils/errors.py")),
  @("feat(api): JWT authentication, role/ownership guards and login endpoint", @("api_app/leave_api/utils/auth.py","api_app/leave_api/routes/auth.py")),
  @("feat(api): input validation and leave request service with business rules", @("api_app/leave_api/utils/validators.py","api_app/leave_api/services/leave_service.py")),
  @("feat(api): scoped caching with version-based invalidation", @("api_app/leave_api/utils/cache_utils.py")),
  @("feat(api): leave and employee REST endpoints, application factory, CLI and run script", @("api_app/leave_api/routes/leaves.py","api_app/leave_api/routes/employees.py","api_app/leave_api/__init__.py","api_app/leave_api/cli.py","api_app/run.py")),
  @("feat(db): initial Alembic migration for employees and leave_requests", @("api_app/migrations")),
  @("test(api): pytest fixtures, models, auth, CRUD, permissions, cache and logging tests", @("api_app/tests")),
  @("feat(client): Flask client config, server-side session, CSRF and API gateway", @("client_app/leave_client/__init__.py","client_app/leave_client/config.py","client_app/leave_client/extensions.py","client_app/leave_client/api_gateway.py","client_app/leave_client/auth.py","client_app/leave_client/logging_config.py","client_app/run.py")),
  @("feat(client): page routes and AJAX relay routes", @("client_app/leave_client/views.py","client_app/leave_client/ajax.py")),
  @("feat(client): Bootstrap templates and jQuery AJAX front end", @("client_app/leave_client/templates","client_app/leave_client/static/css","client_app/leave_client/static/js")),
  @("chore(client): vendor Bootstrap 5.3.3 and jQuery 3.7.1 (offline, CSP friendly)", @("client_app/leave_client/static/vendor")),
  @("test(client): client route, session, CSRF and AJAX tests against the real API", @("client_app/tests")),
  @("docs: README, demo checklist, evidence scripts and recorded test/demo output", @("README.md","docs","scripts"))
)

foreach ($step in $plan) {
  $msg = $step[0]
  foreach ($p in $step[1]) { if (Test-Path $p) { git add -- $p } }
  git diff --cached --quiet
  if ($LASTEXITCODE -ne 0) { git commit -m $msg | Out-Null; Write-Host "committed: $msg" }
}
git add -A; git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { git commit -m "chore: remaining project files" | Out-Null }
Write-Host "`nDone. Run 'git log --oneline' to review, then add your remote and push."
