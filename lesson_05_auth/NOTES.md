# Lesson 5 — Authentication & Authorization (Passwords + JWT)

Lesson 4 protected write endpoints with one shared API key, which tells you **nothing about
who** is calling. Lesson 5 adds real **users**:

* **Register** → password stored as an **Argon2 hash**
* **Login** → receive a signed **JWT access token**
* Send `Authorization: Bearer <token>` → the API knows **who you are**
* **Ownership**: you can only edit or delete **your own** items; admins can edit or delete any item

| Word | Question | Failure code |
|---|---|---|
| **Authentication** | *Who are you?* | **401** Unauthorized (missing or bad token) |
| **Authorization** | *Are you allowed to do this?* | **403** Forbidden (valid user, not allowed) |

## What changed vs Lesson 4

```
lesson_05_auth/
├── app/
│   ├── core/security.py          ← hashing + JWT create/decode                [NEW]
│   ├── core/config.py            ← JWT secret/algorithm/expiry (API key removed) [CHANGED]
│   ├── db/base.py                ← constraint NAMING CONVENTION                [CHANGED]
│   ├── models/user.py            ← users table                                 [NEW]
│   ├── models/item.py            ← + owner_id FK, relationship                 [CHANGED]
│   ├── schemas/user.py           ← UserCreate / UserRead / Token               [NEW]
│   ├── services/user_service.py  ← create, authenticate                        [NEW]
│   ├── services/item_service.py  ← owner on create, can_modify(), owner filter [CHANGED]
│   ├── api/deps.py               ← get_current_user, superuser, owned item     [CHANGED]
│   ├── api/routes/auth.py        ← /auth/register, /auth/login, /users/me      [NEW]
│   ├── api/routes/admin.py       ← /admin/users (superuser only)               [NEW]
│   ├── api/routes/items.py       ← login required to write; /items/mine        [CHANGED]
│   └── cli.py                    ← create the first superuser                  [NEW]
├── alembic/versions/…_add_users_and_item_owner.py                              [NEW]
└── tests/ test_auth.py, test_security.py (+ ownership tests)                   [NEW]
```

### ⚠️ API changes for clients
| Before (Lesson 4) | Now (Lesson 5) |
|---|---|
| `X-API-Key: dev-secret-key` header | `Authorization: Bearer <JWT>` header |
| anyone with the key could edit any item | only the **owner** (or an admin) can edit or delete |
| — | `POST /auth/register`, `POST /auth/login`, `GET /users/me`, `GET /items/mine`, `GET /admin/users` |
| item JSON | + `owner_id` |

## The login flow

```
1. POST /auth/register  {email, password}
        → password ──argon2──▶ "$argon2id$v=19$m=65536…"  saved in users.hashed_password

2. POST /auth/login     form: username=<email>, password=<password>
        → verify hash → create JWT {sub: user_id, exp: now+30min, type: access}
        ◀── {"access_token": "eyJhbGc…", "token_type": "bearer", "expires_in": 1800}

3. GET /items/mine      Header: Authorization: Bearer eyJhbGc…
        → oauth2_scheme reads header → decode_access_token (check signature + expiry)
        → load user from DB (must exist and be active) → route gets `user`
```

## Key concepts

### 1. Password hashing (`core/security.py`)
```python
password_hash = PasswordHash.recommended()   # Argon2 (via pwdlib)
hash_password("secret") -> "$argon2id$..."   # one-way, random salt each time
verify_password("secret", hashed) -> True
```
* **Never** store or log plain passwords. If the database leaks, hashes can't simply be reversed.
* Argon2 is **deliberately slow**, which makes billions of guesses too expensive.
* **Salt**: the same password produces different hashes (test: `test_hash_is_salted_and_verifiable`).
* `max_length=128` on the password stops someone sending a 1 MB "password" to overload the server.
* ❌ Don't use MD5, SHA-256 or bcrypt-with-truncation for passwords. Argon2 is the current recommendation.

### 2. JWT (JSON Web Token)
```
eyJhbGciOiJIUzI1NiJ9 . eyJzdWIiOiIxIiwiZXhwIjoxNzM…  . 3nB8x…
      header                 payload (base64)            signature
```
* The **payload can be read by anyone** (paste a token into jwt.io), so never put secrets in it.
* The **signature** (HMAC with `JWT_SECRET_KEY`) proves *we* created it and nobody changed it.
* **Stateless**: the server doesn't store tokens, it just checks the signature.
* Claims we use: `sub` (user id), `exp` (expiry), `iat` (issued at), `type`.
* Always decode with `algorithms=[...]`, which blocks the **`alg: none` attack**
  (tested in `test_alg_none_attack_rejected`).
* `JWT_SECRET_KEY`: long and random, **different for each environment**, kept only in `.env` or a secrets manager.
  Anyone with it can create a token for any user.

### 3. `OAuth2PasswordBearer` + `OAuth2PasswordRequestForm`
* Login uses the OAuth2 standard: **form fields** `username` + `password` (not JSON).
  We put the email in `username`.
* That's why **Swagger's "Authorize" 🔒 button** works: click it, log in, and every
  request from `/docs` then sends the token automatically.

### 4. `get_current_user`: the key dependency
```python
def get_current_user(token = Depends(oauth2_scheme), settings, users) -> User:
    payload = decode_access_token(token, settings)   # signature + expiry
    user = users.get(int(payload["sub"]))
    if user is None or not user.is_active: raise 401
    return user

CurrentUserDep = Annotated[User, Depends(get_current_user)]
```
Add `user: CurrentUserDep` to any route and it requires login.
The DB lookup means a **disabled user is blocked immediately**, even if they still have a valid token.

### 5. Authorization in layers of dependencies
```python
ItemDep       → load item or 404
OwnedItemDep  → ItemDep + CurrentUserDep + owner check → 403
SuperUserDep  → CurrentUserDep + is_superuser → 403
```
Order matters: a missing item returns **404 before 403**.
The rule itself lives in the service: `ItemService.can_modify(item, user)`.

### 6. Never trust the client about identity
`ItemCreate` has **no `owner_id`**. The owner is always the user from the token.
A client sending `"owner_id": 999` is ignored (tested).

### 7. Security details that matter
| Detail | Why |
|---|---|
| The same error for wrong password and unknown email | Attackers can't find out which emails are registered |
| `DUMMY_HASH` check when the email doesn't exist | Login takes the same time either way (prevents timing attacks) |
| Lower-case emails | `Alice@X.com` and `alice@x.com` are the same account |
| DB `UNIQUE` on email + catch `IntegrityError` | Stops duplicates even when two requests arrive at the same moment |
| `UserRead` has no password field | The hash can **never** leak in a response |
| `WWW-Authenticate: Bearer` on 401 | Required by the HTTP spec |
| Admins are created only through the CLI | Nobody can make themselves admin through the API |

### 8. Migration naming convention (we hit this!)
Autogenerate created the foreign key **without a name**, so `alembic downgrade` would fail
(Alembic even printed a WARNING in the file). Fix:
```python
class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={"fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s", ...})
```
and we named it by hand in this migration. We then checked `upgrade → downgrade → upgrade`.
👉 Add a naming convention on **day one** of every project.

### 9. Route order
`GET /items/mine` is declared **before** `GET /items/{item_id}`. Otherwise FastAPI
would try to treat `"mine"` as an item id and return a 422 error.

### Limitations (fixed in later lessons or production)
* No **refresh tokens** or logout. An access token is valid until `exp`, so keep expiry short.
* No **rate limiting** on `/auth/login`, so brute force is possible. Add it in production.
* No email verification or password reset yet.

## Run it
```powershell
cd C:\Users\hp\Desktop\FastAPI\lesson_05_auth
..\.venv\Scripts\Activate.ps1
alembic upgrade head
python -m app.cli create-superuser admin@example.com "AdminPass123"   # first admin
fastapi dev app/main.py           # http://127.0.0.1:8000/docs
pytest -v                         # 33 tests
```
In `/docs`: **POST /auth/register**, then the **Authorize** 🔒 button (email in *username*),
then create items, try `/items/mine`, and try editing another user's item (403).

## Key notes to remember
* 401 = who are you? 403 = you're not allowed.
* Hash passwords with Argon2; never store, log or return them.
* A JWT is signed, **not encrypted**. Keep the secret safe and expiry short.
* Always decode with an explicit `algorithms=[...]`.
* Identity comes from the token, never from the request body.
* Give the same error for "no user" and "wrong password".
* Name your DB constraints (naming convention) and test downgrades.

## Practice tasks
1. Add `PATCH /users/me` to change `full_name`, and `POST /users/me/password` that
   needs the **old** password before setting a new one.
2. Add `POST /admin/users/{id}/deactivate` (superuser only), then check that user's
   existing token stops working.
3. Add a refresh token: a long-lived token with `type: "refresh"` and a `/auth/refresh` endpoint.
   Make sure a refresh token **can't** be used as an access token (`type` check).
4. Add a `role` column (`user`, `editor`, `admin`) and a parameterized dependency
   `RequireRole("editor")` (callable class, like `SortParams` in Lesson 4).

**Next — Lesson 6:** Async: `async def` vs `def`, async SQLAlchemy, `httpx` calls
to other APIs, background tasks, and `lifespan` startup/shutdown.
