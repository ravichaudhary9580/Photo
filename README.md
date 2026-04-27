# Background Remover Web App

A self-hosted web app that removes image backgrounds using AI (rembg + u2net).

## Files

```
bg-remover/
├── main.py           # FastAPI backend
├── index.html        # Frontend (served by FastAPI)
├── requirements.txt  # Python dependencies
└── README.md
```

## Quick Start

### 1. Install Python dependencies

```bash
pip install -r requirements.txt
```

> **First run note:** rembg will automatically download the u2net AI model (~170MB).
> This only happens once — subsequent runs are instant.

### 2. Run the server

```bash
uvicorn main:app --reload
```

### 3. Open in browser

Visit: [http://localhost:8000](http://localhost:8000)

---

## Features

- Drag & drop or click to upload images (PNG, JPG, WEBP, up to 10MB)
- AI background removal powered by **rembg** (u2net model)
- Alpha matting toggle for smoother edges on hair & fine details
- Background fill options: transparent, white, black, gray
- Multiple model options: u2net (general), u2net_human (portraits), isnet (high detail)
- Download result as PNG with transparency preserved
- Original / Result tab comparison

## API Endpoint

```
POST /remove-bg
Content-Type: multipart/form-data

Fields:
  file           - image file (required)
  alpha_matting  - true/false (optional, default: true)
  bg_color       - transparent | white | black | gray (optional)
  model          - u2net | u2net_human_seg | isnet-general-use (optional)
```

## GPU Acceleration (optional)

For faster processing with an NVIDIA GPU:

```bash
pip install onnxruntime-gpu
```

## Deployment

To deploy on a server (e.g. Ubuntu VPS):

```bash
# Install dependencies
pip install -r requirements.txt

# Run with multiple workers
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

Then point Nginx or Caddy at port 8000 as a reverse proxy.
