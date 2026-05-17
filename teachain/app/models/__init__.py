"""Import all models so Alembic can detect them."""
from app.models.farmer import Farmer
from app.models.factory import Factory
from app.models.field import Field
from app.models.delivery import Delivery, DeliveryAllocation
from app.models.payment import Payment, PaymentDeduction, DeductionTemplate
from app.models.inventory import Inventory, InputAllocation
from app.models.expense import Expense
from app.models.pruning import PruningRecord
from app.models.weather import WeatherData
from app.models.sms_inbox import SmsInbox
from app.models.forecast import ForecastCache, AdvisoryLog
from app.models.bonus import FactoryBonusPolicy, BonusPayment
from app.models.labour_rate import LabourRate

__all__ = [
    "Farmer", "Factory", "Field",
    "Delivery", "DeliveryAllocation",
    "Payment", "PaymentDeduction", "DeductionTemplate",
    "Inventory", "InputAllocation",
    "Expense", "PruningRecord",
    "WeatherData", "SmsInbox",
    "ForecastCache", "AdvisoryLog",
    "FactoryBonusPolicy", "BonusPayment",
    "LabourRate",
]
