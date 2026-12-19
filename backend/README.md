# ReUtsav backend (FastAPI)

Follows the blueprint's `/api/v1` contract. Data is held in memory in `app/main.py` (`DB`) so it resets on restart. Swap `DB` for DynamoDB repositories later.

```bash
python -m venv .venv && .venv\Scripts\activate    # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload                     # http://localhost:8000/docs
```
Dev login: `POST /api/v1/auth/login` with `admin@reutsav.in`, `help@annapurna.org` or `hello@phool.in` and password `demo1234`. Send the returned token as `Authorization: Bearer <token>`.

Rules enforced: only an admin can mark food eligible; unreviewed food is hidden from partners and cannot be requested or matched; duplicate requests are blocked; a request completes only after both the organizer and the partner confirm.
Dev auth only. Use Cognito or signed tokens and a real password hash before any pilot.
