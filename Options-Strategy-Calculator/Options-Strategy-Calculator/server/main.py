import io
import csv
import hmac
import hashlib
import logging
import os
from datetime import date
from fastapi import FastAPI, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, FileResponse

from server.models.schemas import OptionsComputeRequest
from server.services.compute import compute_options
from server.services.pdf_generator import generate_options_pdf
from server.services.sequential_pdf import generate_sequential_pdf, generate_sequential_call_pdf

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_ACCESS_CODE = os.environ.get("ACCESS_CODE") or os.environ.get("VITE_ACCESS_CODE") or ""
_SESSION_SECRET = os.environ.get("SESSION_SECRET", "dev-secret")

def _make_token() -> str:
    return hmac.new(_SESSION_SECRET.encode(), _ACCESS_CODE.encode(), hashlib.sha256).hexdigest()

def _token_valid(token: str) -> bool:
    if not _ACCESS_CODE:
        return True
    try:
        return hmac.compare_digest(token, _make_token())
    except Exception:
        return False


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api/") or path == "/api/auth":
            return await call_next(request)
        if not _ACCESS_CODE:
            return await call_next(request)
        if request.method == "OPTIONS":
            return await call_next(request)
        auth = request.headers.get("Authorization", "")
        token = auth[7:] if auth.startswith("Bearer ") else ""
        if not _token_valid(token):
            return JSONResponse({"detail": "Unauthorized"}, status_code=401)
        return await call_next(request)


app = FastAPI(title="Options Overlay Analyzer")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(AuthMiddleware)


@app.post("/api/auth")
def api_auth(body: dict):
    code = body.get("code", "")
    if not _ACCESS_CODE:
        return {"token": ""}
    if not hmac.compare_digest(code, _ACCESS_CODE):
        return JSONResponse({"detail": "Invalid access code"}, status_code=401)
    return {"token": _make_token()}


@app.get("/api/quote")
def api_quote(ticker: str = Query(...)):
    from server.services.market_data import get_quote
    return get_quote(ticker)


@app.get("/api/options")
def api_options(ticker: str = Query(...)):
    from server.services.market_data import get_options_chain
    return get_options_chain(ticker)


@app.get("/api/dividend")
def api_dividend(ticker: str = Query(...)):
    from server.services.market_data import get_dividend_yield
    return get_dividend_yield(ticker)


@app.get("/api/treasury_curve")
def api_treasury_curve():
    from server.services.market_data import get_treasury_curve
    return get_treasury_curve()


@app.post("/api/options/compute")
def api_options_compute(req: OptionsComputeRequest):
    position = {
        "ticker": req.position.ticker,
        "shares": req.position.shares,
        "purchase_date": str(req.position.purchase_date),
        "cost_basis": req.position.cost_basis,
        "client_name": req.position.client_name,
        "spot_price": req.position.spot_price,
        "dividend_yield": req.position.dividend_yield,
    }
    legs = []
    for l in req.legs:
        legs.append({
            "option_type": l.option_type,
            "side": l.side,
            "strike": l.strike,
            "expiration": str(l.expiration),
            "contracts": l.contracts,
            "premium": l.premium,
            "iv": l.iv,
        })
    settings = req.settings.model_dump()
    return compute_options(position, legs, settings)


@app.post("/api/options/pdf")
def api_options_pdf(req: OptionsComputeRequest):
    position = {
        "ticker": req.position.ticker,
        "shares": req.position.shares,
        "purchase_date": str(req.position.purchase_date),
        "cost_basis": req.position.cost_basis,
        "client_name": req.position.client_name,
        "spot_price": req.position.spot_price,
        "dividend_yield": req.position.dividend_yield,
    }
    legs = []
    for l in req.legs:
        legs.append({
            "option_type": l.option_type,
            "side": l.side,
            "strike": l.strike,
            "expiration": str(l.expiration),
            "contracts": l.contracts,
            "premium": l.premium,
            "iv": l.iv,
        })
    settings = req.settings.model_dump()
    result = compute_options(position, legs, settings)
    strategy = result.get("strategy_type", "")
    if strategy == "Sequential Collar Overlay":
        pdf_bytes = generate_sequential_pdf(result)
    elif strategy in ("Sequential Covered Call", "Partial Sequential Covered Call"):
        pdf_bytes = generate_sequential_call_pdf(result)
    else:
        pdf_bytes = generate_options_pdf(result)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=options_analysis_{req.position.ticker}.pdf"}
    )


@app.post("/api/options/csv")
def api_options_csv(req: OptionsComputeRequest):
    position = {
        "ticker": req.position.ticker,
        "shares": req.position.shares,
        "purchase_date": str(req.position.purchase_date),
        "cost_basis": req.position.cost_basis,
        "client_name": req.position.client_name,
        "spot_price": req.position.spot_price,
        "dividend_yield": req.position.dividend_yield,
    }
    legs = []
    for l in req.legs:
        legs.append({
            "option_type": l.option_type,
            "side": l.side,
            "strike": l.strike,
            "expiration": str(l.expiration),
            "contracts": l.contracts,
            "premium": l.premium,
            "iv": l.iv,
        })
    settings = req.settings.model_dump()
    result = compute_options(position, legs, settings)

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["Payoff Table"])
    writer.writerow(["Price", "Strategy P&L", "Underlying P&L", "Combined P&L", "% Return (from Basis)"])
    for g in result.get("grid", []):
        writer.writerow([g["price"], g["strategy_pnl"], g["underlying_pnl"], g["combined_pnl"], g["pct_return"]])

    writer.writerow([])
    writer.writerow(["Greeks"])
    writer.writerow(["Leg", "Delta", "Gamma", "Vega", "Theta/Day"])
    for g in result.get("greeks", []):
        writer.writerow([g["label"], g["delta"], g["gamma"], g["vega"], g["theta_daily"]])

    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=options_data_{req.position.ticker}.csv"}
    )


dist_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "client", "dist")
if os.path.exists(dist_dir):
    assets_dir = os.path.join(dist_dir, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="static_assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        file_path = os.path.join(dist_dir, full_path)
        if os.path.isfile(file_path):
            return FileResponse(file_path, headers={"Cache-Control": "no-cache"})
        index_path = os.path.join(dist_dir, "index.html")
        return FileResponse(index_path, headers={"Cache-Control": "no-cache"})
