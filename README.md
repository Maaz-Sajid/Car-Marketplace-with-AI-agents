# Car Marketplace AI

This project is a complete local car marketplace web application built with:
- **Backend:** Python + FastAPI
- **Frontend:** React
- **AI / Data:** ChromaDB, Ollama (optional), Pandas
- **External APIs:** CarQuery API, Unsplash dynamic images

## Folder structure

- `backend/` - FastAPI server and AI agents
- `frontend/` - React application
- `backend/data/` - CSV storage for users, listings, and fraud records

## Setup Instructions

### 1. Python dependencies

Open a terminal in `backend/`:

```powershell
cd "d:\6th Semester\AI Lab\Project\backend"
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Node.js dependencies

Open a terminal in `frontend/`:

```powershell
cd "d:\6th Semester\AI Lab\Project\frontend"
npm install
```

### 3. Ollama setup (optional but recommended)

Install Ollama from https://ollama.com and start a local model:

```powershell
ollama pull llama2
ollama serve
```

If you want the backend to use Ollama over HTTP, set:

```powershell
$env:OLLAMA_HTTP=1
$env:OLLAMA_URL="http://127.0.0.1:11434"
$env:OLLAMA_MODEL="llama2"
```

### 4. ChromaDB setup

ChromaDB is configured in the backend automatically with persistence in `backend/.chromadb`.
No manual setup is required beyond installing `chromadb`.

### 5. Running the backend

```powershell
cd "d:\6th Semester\AI Lab\Project\backend"
venv\Scripts\activate
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 6. Running the frontend

```powershell
cd "d:\6th Semester\AI Lab\Project\frontend"
npm start
```

## API Endpoints

- `POST /signup`
- `POST /login`
- `POST /add-listing`
- `GET /listings`
- `POST /fraud-check`
- `POST /recommend`
- `POST /price-suggest`
- `GET /car-makes`
- `GET /car-models?make=...`

## Example test data

A sample user is already available:
- Email: `test@example.com`
- Password: `Test1234`

A sample listing is preloaded:
- Toyota Corolla GLi 2020, 42,000 km, Petrol, Automatic, Good condition

Use the signup page to create additional users, or login with the sample account.

## Notes

- All data is stored in CSV files under `backend/data/`.
- Fraudulent listings are stored in `backend/data/fraud_listings.csv`.
- No images are uploaded. Listing images are generated dynamically with Unsplash.
- The recommendation and price agents use ChromaDB and Ollama when available, with fallback behavior if not.
