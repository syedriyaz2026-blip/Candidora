import requests

BASE = 'http://127.0.0.1:8000'

# Test auth/me which also uses current_user
login = requests.post(BASE + '/api/auth/login', json={'email': 'admin@candidora.com', 'password': 'admin123456'})
csrf = login.json().get('csrf', '')
session_cookie = login.cookies.get('jobagent_session')

headers = {
    'X-CSRF-Token': csrf,
    'Cookie': 'jobagent_session=' + session_cookie
}

r = requests.get(BASE + '/api/auth/me', headers=headers, timeout=3)
print('/api/auth/me:', r.status_code, '-', r.text[:100])

r = requests.get(BASE + '/api/jobs', headers=headers, timeout=3)
print('/api/jobs:', r.status_code, '-', r.text[:100])

r = requests.get(BASE + '/api/billing/subscription', headers=headers, timeout=3)
print('/api/billing/subscription:', r.status_code, '-', r.text[:100])