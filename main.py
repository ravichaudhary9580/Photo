"""
Passport Photo Maker API
========================
"""
import os
# Must be set before importing rembg so the model downloads to the writable /tmp folder in Vercel
os.environ["U2NET_HOME"] = "/tmp"

from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.responses import Response, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from rembg import remove, new_session
from PIL import Image, ImageDraw, ImageFont
import io, os, math

app = FastAPI(title="Passport Photo Maker API")

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

_session = None

def get_session():
    global _session
    if _session is None:
        print("Downloading or loading AI model for the first time...")
        _session = new_session("u2net")
    return _session

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "image/jpg"}
MAX_SIZE_MB = 10

BG_COLORS = {
    "white": (255, 255, 255, 255),
    "black": (0, 0, 0, 255),
    "gray":  (180, 180, 180, 255),
    "blue":  (67, 114, 196, 255),
}


@app.post("/remove-bg")
async def remove_background(file: UploadFile = File(...)):
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(400, f"Unsupported file type: {file.content_type}")
    data = await file.read()
    if len(data) > MAX_SIZE_MB * 1024 * 1024:
        raise HTTPException(413, "File too large (max 10MB)")
    try:
        img = Image.open(io.BytesIO(data)).convert("RGBA")
        result = remove(img, session=get_session(), alpha_matting=True,
                        alpha_matting_foreground_threshold=240,
                        alpha_matting_background_threshold=10,
                        alpha_matting_erode_size=10)
        if not isinstance(result, Image.Image):
            result = Image.open(io.BytesIO(bytes(result)))
        buf = io.BytesIO()
        result.save(buf, "PNG")
        buf.seek(0)
        return Response(content=buf.read(), media_type="image/png")
    except Exception as e:
        raise HTTPException(500, f"Processing failed: {str(e)}")


@app.post("/compose-passport")
async def compose_passport(
    file: UploadFile = File(...),
    crop_x: float = Form(0),
    crop_y: float = Form(0),
    crop_w: float = Form(1),
    crop_h: float = Form(1),
    bg_color: str = Form("white"),
    text: str = Form(""),
    text2: str = Form(""),
    text_color: str = Form("#000000"),
    text_bg_color: str = Form("none"),
    photo_w_mm: float = Form(35),
    photo_h_mm: float = Form(45),
    count: int = Form(5),
    preview: bool = Form(False),
):
    """
    Compose a print-ready A4 sheet of passport photos.
    crop_x/y/w/h are 0-1 fractions of the source image dimensions.
    """
    data = await file.read()
    try:
        src = Image.open(io.BytesIO(data)).convert("RGBA")
    except Exception:
        raise HTTPException(400, "Invalid image")

    # ── Crop ──────────────────────────────────────────────
    W, H = src.size
    x0 = int(crop_x * W)
    y0 = int(crop_y * H)
    x1 = int((crop_x + crop_w) * W)
    y1 = int((crop_y + crop_h) * H)
    x0, x1 = max(0, x0), min(W, x1)
    y0, y1 = max(0, y0), min(H, y1)
    cropped = src.crop((x0, y0, x1, y1))

    # ── Background fill ───────────────────────────────────
    if bg_color.startswith("#"):
        try:
            rb = int(bg_color[1:3], 16)
            gb = int(bg_color[3:5], 16)
            bb = int(bg_color[5:7], 16)
            fill = (rb, gb, bb, 255)
        except Exception:
            fill = (255, 255, 255, 255)
    else:
        fill = BG_COLORS.get(bg_color, (255, 255, 255, 255))
        
    bg = Image.new("RGBA", cropped.size, fill)
    bg.paste(cropped, mask=cropped.split()[3])
    photo = bg.convert("RGB")

    # ── Optional text overlay ─────────────────────────────
    t1 = text.strip()
    t2 = text2.strip()
    if t1 or t2:
        draw = ImageDraw.Draw(photo)
        font_size = max(11, photo.height // 20)
        try:
            font = ImageFont.truetype("arial.ttf", font_size)
        except Exception:
            font = ImageFont.load_default()
        # Parse hex color
        try:
            r = int(text_color[1:3], 16)
            g = int(text_color[3:5], 16)
            b = int(text_color[5:7], 16)
            tc = (r, g, b)
        except Exception:
            tc = (0, 0, 0)
        
        lines = [t for t in [t1, t2] if t]
        line_height = font_size + 4
        total_h = len(lines) * line_height
        current_y = photo.height - total_h - 4
        
        # Draw background if requested
        if text_bg_color != "none":
            try:
                rb = int(text_bg_color[1:3], 16)
                gb = int(text_bg_color[3:5], 16)
                bb = int(text_bg_color[5:7], 16)
                tbc = (rb, gb, bb, 150) # Adding transparency
            except Exception:
                tbc = (255, 255, 255, 150)
                
            # Create a transparent overlay for the background
            overlay = Image.new('RGBA', photo.size, (0, 0, 0, 0))
            overlay_draw = ImageDraw.Draw(overlay)
            overlay_draw.rectangle([
                0, 
                current_y - 2, 
                photo.width, 
                photo.height
            ], fill=tbc)
            photo = Image.alpha_composite(photo.convert('RGBA'), overlay).convert('RGB')
            draw = ImageDraw.Draw(photo)

        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=font)
            tw = bbox[2] - bbox[0]
            tx = (photo.width - tw) // 2
            draw.text((tx, current_y), line, fill=tc, font=font)
            current_y += line_height

    # ── A4 sheet tiling (300 DPI) ─────────────────────────
    DPI = 300
    MM_PER_INCH = 25.4
    GAP_PX = int(2 / MM_PER_INCH * DPI)   # 2mm gap

    pw = int(photo_w_mm / MM_PER_INCH * DPI)
    ph = int(photo_h_mm / MM_PER_INCH * DPI)
    photo_resized = photo.resize((pw, ph), Image.Resampling.LANCZOS)

    if preview:
        buf = io.BytesIO()
        photo_resized.save(buf, "JPEG", dpi=(DPI, DPI), quality=95)
        buf.seek(0)
        return Response(content=buf.read(), media_type="image/jpeg")

    a4_w = int(210 / MM_PER_INCH * DPI)
    a4_h = int(297 / MM_PER_INCH * DPI)
    sheet = Image.new("RGB", (a4_w, a4_h), (255, 255, 255))

    # Use the requested count instead of hardcoding 5 or 7
    # Determine how many columns can fit horizontally
    max_cols = (a4_w - int(20 / MM_PER_INCH * DPI)) // (pw + GAP_PX)
    if max_cols < 1: max_cols = 1
    
    cols = min(count, max_cols)
    rows = math.ceil(count / cols) if cols > 0 else 1

    margin_x = (a4_w - cols * pw - (cols - 1) * GAP_PX) // 2
    margin_y = int(10 / MM_PER_INCH * DPI) # 10mm top margin

    placed = 0
    for r in range(rows):
        for c in range(cols):
            if placed >= count:
                break
            x = margin_x + c * (pw + GAP_PX)
            y = margin_y + r * (ph + GAP_PX)
            sheet.paste(photo_resized, (x, y))
            placed += 1

    buf = io.BytesIO()
    sheet.save(buf, "JPEG", dpi=(DPI, DPI), quality=95)
    buf.seek(0)
    return Response(content=buf.read(), media_type="image/jpeg",
                    headers={"Content-Disposition": "inline; filename=passport-sheet.jpg"})


@app.get("/health")
@app.head("/health")
def health():
    return {"status": "ok"}


@app.get("/")
@app.head("/")
def serve_frontend():
    return FileResponse(os.path.join(os.path.dirname(__file__), "index.html"))

@app.get("/remote.html")
def serve_remote():
    return FileResponse(os.path.join(os.path.dirname(__file__), "remote.html"))

# ── Remote Camera Endpoints ─────────────────────────────
import uuid

# Memory storage for remote sessions: { session_id: { "status": "waiting"|"uploaded", "photo": bytes, "content_type": str } }
REMOTE_SESSIONS = {}

@app.get("/api/remote-session")
def create_remote_session():
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # doesn't even have to be reachable
        s.connect(('10.255.255.255', 1))
        IP = s.getsockname()[0]
    except Exception:
        IP = '127.0.0.1'
    finally:
        s.close()
        
    session_id = str(uuid.uuid4())
    REMOTE_SESSIONS[session_id] = {"status": "waiting"}
    return {"session_id": session_id, "ip": IP}

@app.post("/remote-upload/{session_id}")
async def remote_upload(session_id: str, file: UploadFile = File(...)):
    if session_id not in REMOTE_SESSIONS:
        raise HTTPException(404, "Session not found")
    
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(400, "Unsupported file type")
        
    data = await file.read()
    if len(data) > MAX_SIZE_MB * 1024 * 1024:
        raise HTTPException(413, "File too large")
        
    REMOTE_SESSIONS[session_id] = {
        "status": "uploaded",
        "photo": data,
        "content_type": file.content_type
    }
    return {"status": "success"}

@app.get("/remote-status/{session_id}")
def check_remote_status(session_id: str):
    if session_id not in REMOTE_SESSIONS:
        raise HTTPException(404, "Session not found")
    return {"status": REMOTE_SESSIONS[session_id]["status"]}

@app.get("/remote-photo/{session_id}")
def get_remote_photo(session_id: str):
    if session_id not in REMOTE_SESSIONS:
        raise HTTPException(404, "Session not found")
    
    session_data = REMOTE_SESSIONS[session_id]
    if session_data["status"] != "uploaded":
        raise HTTPException(400, "Photo not uploaded yet")
        
    # Give the photo and delete the session data to free memory
    data = session_data["photo"]
    ctype = session_data["content_type"]
    del REMOTE_SESSIONS[session_id]
    
    return Response(content=data, media_type=ctype)

if __name__ == "__main__":
    import uvicorn
    from dotenv import load_dotenv
    load_dotenv()
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
