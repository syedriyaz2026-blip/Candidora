# Local Demo Credentials

These credentials are for local development only. Demo seeding is blocked when `APP_ENV=production`.

| Role | Email | Password |
|---|---|---|
| Candidate | `demo@example.com` | `Candidora-Candidate-2026!` |
| Agency owner | `agency@example.com` | `Candidora-Agency-2026!` |

Create or refresh the local demo data with:

```powershell
.\scripts\start-local.ps1 -Seed
```

The seed creates an illustrative candidate workspace and a verified illustrative agency workspace. It does not send applications or emails. Do not use these credentials in a deployed or shared environment.
