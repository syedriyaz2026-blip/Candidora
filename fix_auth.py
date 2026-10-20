path = "backend/api/auth.py"
with open(path) as f:
    content = f.read()

if "from backend.api_gateway import" not in content:
    content = content.replace(
        "from backend.security import (",
        "from backend.api_gateway import limiter\nfrom backend.security import ("
    )

content = content.replace(
    '@router.post("/login")',
    '@limiter.limit("10/minute")\n@router.post("/login")'
)

with open(path, "w") as f:
    f.write(content)

print("Done")