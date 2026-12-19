from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from backend.database import get_db_status
from backend.security import get_optional_admin_for_page

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(include_in_schema=False)


def _base_context(request: Request, page_id: str, title: str, user=None) -> dict:
    return {
        "request": request,
        "page_id": page_id,
        "title": f"{title} | SafeDriveVisionAI",
        "user": user,
        "db_status": get_db_status(),
    }


@router.get("/", response_class=HTMLResponse)
def home_page(request: Request):
    user = get_optional_admin_for_page(request)
    return templates.TemplateResponse(
        request=request,
        name="home.html",
        context=_base_context(request, "home", "AI-Powered Driver Safety & Fleet Monitoring", user),
    )


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    user = get_optional_admin_for_page(request)
    next_url = request.query_params.get("next", "/dashboard")
    if not next_url.startswith("/"):
        next_url = "/dashboard"
    if user:
        return RedirectResponse(url=next_url, status_code=302)
    ctx = _base_context(request, "login", "Sign In", None)
    ctx["next_url"] = next_url
    return templates.TemplateResponse(request=request, name="login.html", context=ctx)


@router.get("/signup", response_class=HTMLResponse)
def signup_page(request: Request):
    user = get_optional_admin_for_page(request)
    if user:
        return RedirectResponse(url="/dashboard", status_code=302)
    return templates.TemplateResponse(
        request=request,
        name="signup.html",
        context=_base_context(request, "signup", "Create Account", None),
    )


@router.get("/contact", response_class=HTMLResponse)
def contact_page(request: Request):
    user = get_optional_admin_for_page(request)
    return templates.TemplateResponse(
        request=request,
        name="contact.html",
        context=_base_context(request, "contact", "Contact Us", user),
    )


@router.get("/privacy", response_class=HTMLResponse)
@router.get("/privacy-policy", response_class=HTMLResponse)
def privacy_page(request: Request):
    user = get_optional_admin_for_page(request)
    return templates.TemplateResponse(
        request=request,
        name="privacy.html",
        context=_base_context(request, "privacy", "Privacy Policy", user),
    )


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request):
    user = get_optional_admin_for_page(request)
    if not user:
        return RedirectResponse(url=f"/login?next={quote('/dashboard', safe='/')}", status_code=302)
    ctx = _base_context(request, "dashboard", "Command Dashboard", user)
    base_url = str(request.base_url).rstrip("/")
    if request.headers.get("x-forwarded-proto") == "https" and base_url.startswith("http://"):
        base_url = "https://" + base_url.removeprefix("http://")
    ctx["alert_api_url"] = f"{base_url}/api/alert"
    return templates.TemplateResponse(request=request, name="dashboard.html", context=ctx)
