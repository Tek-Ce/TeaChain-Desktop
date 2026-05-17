"""TeaChain FastAPI application entry point."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings

settings = get_settings()

app = FastAPI(title="TeaChain API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/v1/health")
async def health():
    return {"status": "ok", "service": "teachain"}


# Routers registered after all routes are built (imported lazily to avoid circular issues)
def register_routers():
    from app.api.v1.routes import auth, factories, fields, deliveries, payments, deduction_templates
    from app.api.v1.routes import inventory, expenses, profitability, pruning, fertilizer
    from app.api.v1.routes import weather, forecast, advisory, reports, sms
    from app.api.v1.routes import excel_import, bonus, settings

    app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
    app.include_router(factories.router, prefix="/api/v1/factories", tags=["factories"])
    app.include_router(fields.router, prefix="/api/v1/fields", tags=["fields"])
    app.include_router(deliveries.router, prefix="/api/v1/deliveries", tags=["deliveries"])
    app.include_router(payments.router, prefix="/api/v1/payments", tags=["payments"])
    app.include_router(deduction_templates.router, prefix="/api/v1/deduction-templates", tags=["deduction-templates"])
    app.include_router(inventory.router, prefix="/api/v1/inventory", tags=["inventory"])
    app.include_router(expenses.router, prefix="/api/v1/expenses", tags=["expenses"])
    app.include_router(profitability.router, prefix="/api/v1/profitability", tags=["profitability"])
    app.include_router(pruning.router, prefix="/api/v1/pruning", tags=["pruning"])
    app.include_router(fertilizer.router, prefix="/api/v1/fertilizer", tags=["fertilizer"])
    app.include_router(weather.router, prefix="/api/v1/weather", tags=["weather"])
    app.include_router(forecast.router, prefix="/api/v1/forecast", tags=["forecast"])
    app.include_router(advisory.router, prefix="/api/v1/advisory", tags=["advisory"])
    app.include_router(reports.router, prefix="/api/v1/reports", tags=["reports"])
    app.include_router(sms.router, prefix="/api/v1/sms", tags=["sms"])
    app.include_router(excel_import.router, prefix="/api/v1/import", tags=["import"])
    app.include_router(bonus.router, prefix="/api/v1/bonus", tags=["bonus"])
    app.include_router(settings.router, prefix="/api/v1/settings", tags=["settings"])


register_routers()
