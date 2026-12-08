import copy
import csv
import itertools
import json
import pickle
import time
from collections import deque
from dataclasses import dataclass, fields
from pathlib import Path
from datetime import date, datetime, timedelta
from enum import Enum


class OrderStatus(Enum):
    NEW = "Нове"
    PAID = "Оплачене"
    SHIPPED = "Відправлене"
    CANCELLED = "Скасоване"
    EXPIRED = "Прострочене"


class ProductCategory(Enum):
    ELECTRONICS = "Електроніка"
    CLOTHING = "Одяг"
    FOOD = "Продукти харчування"
    OTHER = "Інше"


@dataclass
class Customer:
    username: str
    email: str
    city: str


@dataclass(frozen=True)
class StoreConfig:
    store_name: str
    max_price: float
    page_size: int
    backup_path: str
    reports_dir: str

    def __post_init__(self):
        if not isinstance(self.store_name, str) or not self.store_name.strip():
            raise ValueError("Назва магазину має бути непорожнім рядком!")
        if isinstance(self.max_price, bool) or not isinstance(self.max_price, (int, float)) \
                or self.max_price <= 0:
            raise ValueError("Ліміт ціни має бути додатним числом!")
        if isinstance(self.page_size, bool) or not isinstance(self.page_size, int) or self.page_size < 1:
            raise ValueError("Розмір сторінки має бути цілим числом не менше 1!")
        if not all(isinstance(path, str) and path.strip() for path in (self.backup_path, self.reports_dir)):
            raise ValueError("Шляхи до файлів мають бути непорожніми рядками!")

    @classmethod
    def from_dict(cls, data: dict) -> "StoreConfig":
        if not isinstance(data, dict):
            raise ValueError("Конфігурація має бути JSON-об'єктом!")
        missing = [item.name for item in fields(cls) if item.name not in data]
        if missing:
            raise ValueError(f"У конфігурації відсутні параметри: {', '.join(missing)}")
        return cls(**{item.name: data[item.name] for item in fields(cls)})


class Product:
    MAX_PRICE = 1_000_000

    def __init__(self, sku: str, name: str, price: float, stock: int,
                 category: ProductCategory = ProductCategory.OTHER):
        self.sku = sku
        self.name = name
        self.price = price
        self.stock = stock
        self.category = category

    @property
    def sku(self) -> str:
        return self._sku

    @sku.setter
    def sku(self, value: str):
        if not isinstance(value, str) or len(value.strip()) < 3:
            raise ValueError("Артикул має містити щонайменше 3 символи!")
        self._sku = value.strip()

    @property
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, value: str):
        if not isinstance(value, str) or len(value.strip()) < 3:
            raise ValueError("Назва товару має містити щонайменше 3 символи!")
        self._name = value.strip()

    @property
    def price(self) -> float:
        return self._price

    @price.setter
    def price(self, value: float):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Ціна товару має бути числом!")
        if not 0 < value <= self.MAX_PRICE:
            limit = f"{self.MAX_PRICE:_.0f}".replace("_", " ")
            raise ValueError(f"Ціна товару має бути в межах від 0 (не включно) до {limit} грн!")
        self._price = float(value)

    @property
    def stock(self) -> int:
        return self._stock

    @stock.setter
    def stock(self, value: int):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Кількість на складі має бути цілим числом!")
        if value < 0:
            raise ValueError("Кількість на складі не може бути від'ємною!")
        self._stock = value

    @property
    def category(self) -> ProductCategory:
        return self._category

    @category.setter
    def category(self, value: ProductCategory):
        if not isinstance(value, ProductCategory):
            raise ValueError("Категорія має бути елементом ProductCategory!")
        self._category = value

    def discount_rate(self) -> float:
        return 0.0

    def final_price(self) -> float:
        return round(self.price * (1 - self.discount_rate()), 2)

    def details(self) -> str:
        return ""

    def get_info(self) -> str:
        info = (
            f"[{self.sku}] {self.name} | {self.category.value} | "
            f"{self.price:.2f} -> {self.final_price():.2f} грн | Залишок: {self.stock}"
        )
        details = self.details()
        return f"{info} | {details}" if details else info

    def _repr_arguments(self) -> str:
        return f"sku={self.sku!r}, name={self.name!r}, price={self.price!r}, stock={self.stock!r}"

    def __str__(self) -> str:
        return self.get_info()

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self._repr_arguments()})"

    def __eq__(self, other):
        if not isinstance(other, Product):
            return NotImplemented
        return self.sku == other.sku and self.final_price() == other.final_price()

    def __hash__(self) -> int:
        return hash(self.sku)

    def __lt__(self, other):
        if not isinstance(other, Product):
            return NotImplemented
        return self.final_price() < other.final_price()

    def __add__(self, other):
        if isinstance(other, Product):
            return round(self.final_price() + other.final_price(), 2)
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self._with_service_fee(other)
        return NotImplemented

    def _with_service_fee(self, fee: float) -> "Product":
        if fee < 0:
            raise ValueError("Сервісний збір не може бути від'ємним!")
        marked_up = copy.copy(self)
        marked_up.price = self.price + fee
        return marked_up


class Electronics(Product):
    MAX_WARRANTY_MONTHS = 60

    def __init__(self, sku: str, name: str, price: float, stock: int, warranty_months: int):
        super().__init__(sku, name, price, stock, ProductCategory.ELECTRONICS)
        self.warranty_months = warranty_months

    @property
    def warranty_months(self) -> int:
        return self._warranty_months

    @warranty_months.setter
    def warranty_months(self, value: int):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Гарантійний строк має бути цілим числом місяців!")
        if not 0 <= value <= self.MAX_WARRANTY_MONTHS:
            raise ValueError(f"Гарантійний строк має бути від 0 до {self.MAX_WARRANTY_MONTHS} місяців!")
        self._warranty_months = value

    def discount_rate(self) -> float:
        return 0.10

    def details(self) -> str:
        return f"Гарантія: {self.warranty_months} міс."

    def _repr_arguments(self) -> str:
        return f"{super()._repr_arguments()}, warranty_months={self.warranty_months!r}"


class Clothing(Product):
    SIZES = ("XS", "S", "M", "L", "XL")

    def __init__(self, sku: str, name: str, price: float, stock: int, size: str):
        super().__init__(sku, name, price, stock, ProductCategory.CLOTHING)
        self.size = size

    @property
    def size(self) -> str:
        return self._size

    @size.setter
    def size(self, value: str):
        if value not in self.SIZES:
            raise ValueError(f"Розмір має бути одним із: {', '.join(self.SIZES)}!")
        self._size = value

    def discount_rate(self) -> float:
        return 0.20

    def details(self) -> str:
        return f"Розмір: {self.size}"

    def _repr_arguments(self) -> str:
        return f"{super()._repr_arguments()}, size={self.size!r}"


class FoodProduct(Product):
    EXPIRING_SOON_DAYS = 3

    def __init__(self, sku: str, name: str, price: float, stock: int, expiry_date: date):
        super().__init__(sku, name, price, stock, ProductCategory.FOOD)
        self.expiry_date = expiry_date

    @property
    def expiry_date(self) -> date:
        return self._expiry_date

    @expiry_date.setter
    def expiry_date(self, value: date):
        if not isinstance(value, date) or value < date.today():
            raise ValueError("Термін придатності не може бути в минулому!")
        self._expiry_date = value

    def days_left(self) -> int:
        return (self.expiry_date - date.today()).days

    def discount_rate(self) -> float:
        return 0.30 if self.days_left() <= self.EXPIRING_SOON_DAYS else 0.0

    def details(self) -> str:
        return f"Придатний до: {self.expiry_date:%Y-%m-%d}"

    def _repr_arguments(self) -> str:
        expiry = self.expiry_date
        return f"{super()._repr_arguments()}, expiry_date=date({expiry.year}, {expiry.month}, {expiry.day})"


class ShoppingCart:
    def __init__(self):
        self._lines: dict[str, tuple[Product, int]] = {}

    def add(self, product: Product, quantity: int):
        if not isinstance(product, Product):
            raise TypeError("До кошика можна додати лише об'єкти типу Product!")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Кількість у кошику має бути цілим числом не менше 1!")
        _, current = self._lines.get(product.sku, (product, 0))
        self._lines[product.sku] = (product, current + quantity)

    def lines(self) -> list[tuple[Product, int]]:
        return list(self._lines.values())

    @property
    def total(self) -> float:
        return sum(product.final_price() * quantity for product, quantity in self._lines.values())

    def __len__(self) -> int:
        return len(self._lines)


class Order:
    MAX_QUANTITY = 10
    _id_counter = itertools.count(1)

    def __init__(self, customer: Customer, product: Product, quantity: int):
        self.customer = customer
        self.product = product
        self.quantity = quantity
        self.status = OrderStatus.NEW
        self.created_at = datetime.now()
        self.order_id = f"ORD-{next(Order._id_counter):03d}"

    @classmethod
    def sync_counter(cls, orders: list["Order"]):
        last_number = max((int(order.order_id.split("-")[1]) for order in orders), default=0)
        cls._id_counter = itertools.count(last_number + 1)

    @property
    def quantity(self) -> int:
        return self._quantity

    @quantity.setter
    def quantity(self, value: int):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Кількість у замовленні має бути цілим числом!")
        if not 1 <= value <= self.MAX_QUANTITY:
            raise ValueError(f"Кількість у замовленні має бути від 1 до {self.MAX_QUANTITY}!")
        if value > self.product.stock:
            raise ValueError(f"Недостатньо товару на складі (доступно: {self.product.stock})!")
        self._quantity = value

    @property
    def status(self) -> OrderStatus:
        return self._status

    @status.setter
    def status(self, value: OrderStatus):
        if not isinstance(value, OrderStatus):
            raise ValueError("Статус має бути елементом OrderStatus!")
        self._status = value

    @property
    def total(self) -> float:
        return self.product.final_price() * self._quantity

    def __str__(self) -> str:
        return (f"{self.order_id} | {self.customer.username} | {self.product.name} x{self.quantity} | "
                f"{self.total:.2f} грн | {self.status.value}")

    def __repr__(self) -> str:
        return (f"Order(order_id={self.order_id!r}, sku={self.product.sku!r}, "
                f"quantity={self.quantity!r}, status={self.status})")


DEFAULT_RATES = {"USD": 41.5, "EUR": 45.0}


class CurrencyConverter:
    HISTORY_SIZE = 5

    def __init__(self, rates: dict[str, float]):
        if not rates or any(rate <= 0 for rate in rates.values()):
            raise ValueError("Курси валют мають бути додатними числами!")
        self._rates = dict(rates)
        self._history = deque(maxlen=self.HISTORY_SIZE)
        self.calls_count = 0
        self.total_converted_uah = 0.0

    @property
    def history(self) -> list[tuple[str, float, float]]:
        return list(self._history)

    def __call__(self, amount_uah: float, currency: str) -> float:
        if currency not in self._rates:
            raise ValueError(f"Валюта {currency} не підтримується! Доступні: {', '.join(self._rates)}")
        if isinstance(amount_uah, bool) or not isinstance(amount_uah, (int, float)) or amount_uah <= 0:
            raise ValueError("Сума для конвертації має бути додатним числом!")
        result = round(amount_uah / self._rates[currency], 2)
        self.calls_count += 1
        self.total_converted_uah += amount_uah
        self._history.append((currency, amount_uah, result))
        return result


class ExpiringFoodIterator:
    def __init__(self, products, within_days: int):
        if isinstance(within_days, bool) or not isinstance(within_days, int) or within_days < 0:
            raise ValueError("Кількість днів має бути цілим невід'ємним числом!")
        self._products = tuple(products)
        self._within_days = within_days
        self._index = 0

    def __iter__(self):
        return self

    def __next__(self):
        while self._index < len(self._products):
            product = self._products[self._index]
            self._index += 1
            if isinstance(product, FoodProduct) and product.stock > 0 \
                    and 0 <= product.days_left() <= self._within_days:
                return product
        raise StopIteration


class StoreManager:
    def __init__(self, config_path: str):
        self._base_dir = Path(config_path).resolve().parent
        self._config = self._load_config(config_path)
        Product.MAX_PRICE = self._config.max_price
        self._products: list[Product] = []
        self._orders: list[Order] = []
        self._converter = CurrencyConverter(DEFAULT_RATES)

    @staticmethod
    def _load_config(path: str) -> StoreConfig:
        with open(path, "r", encoding="utf-8") as file:
            config = StoreConfig.from_dict(json.load(file))
        print(f"[System] Налаштування завантажено з {Path(path).name}")
        return config

    def _resolve(self, path: str | Path) -> Path:
        return self._base_dir / path

    def _relative(self, path: Path) -> Path:
        try:
            return path.relative_to(self._base_dir)
        except ValueError:
            return path

    @property
    def config(self) -> StoreConfig:
        return self._config

    @property
    def converter(self) -> CurrencyConverter:
        return self._converter

    @property
    def orders(self) -> list[Order]:
        return list(self._orders)

    def add_product(self, product: Product):
        if not isinstance(product, Product):
            raise TypeError("Менеджер приймає лише об'єкти типу Product!")
        if any(item.sku == product.sku for item in self._products):
            raise ValueError(f"Товар з артикулом {product.sku} уже існує!")
        self._products.append(product)
        print(f"Додано: {product.get_info()}")

    def add_orders(self, orders: list[Order]):
        self._orders.extend(orders)

    def show_all(self, sort_by_price: bool = False):
        if not self._products:
            print("[Info] Каталог порожній.")
            return
        title = "за ціною" if sort_by_price else "у порядку додавання"
        print(f"\n--- Усі товари ({title}) ---")
        products = sorted(self._products) if sort_by_price else self._products
        for product in products:
            print(product.get_info())

    def __getitem__(self, sku: str) -> Product:
        for product in self._products:
            if product.sku == sku:
                return product
        raise KeyError(f"Товар з артикулом {sku} не знайдено")

    def __iter__(self):
        in_stock = [product for product in self._products if product.stock > 0]
        return iter(sorted(in_stock))

    def price_in(self, sku: str, currency: str) -> float:
        return self._converter(self[sku].final_price(), currency)

    def expiring_food(self, within_days: int) -> ExpiringFoodIterator:
        return ExpiringFoodIterator(self._products, within_days)

    def product_pages(self, page_size: int):
        if isinstance(page_size, bool) or not isinstance(page_size, int) or page_size < 1:
            raise ValueError("Розмір сторінки має бути цілим числом не менше 1!")
        return self._paginate(page_size)

    def _paginate(self, page_size: int):
        pages = range(0, len(self._products), page_size)
        for page_number, start in enumerate(pages, 1):
            print(f"[Генератор] Формується сторінка {page_number}")
            yield self._products[start:start + page_size]

    def low_stock(self, threshold: int):
        for product in self._products:
            if product.stock < threshold:
                yield product

    def report_path(self, file_name: str) -> Path:
        directory = self._resolve(self._config.reports_dir)
        directory.mkdir(parents=True, exist_ok=True)
        return directory / file_name

    @staticmethod
    def _write_csv(path: Path, header: list[str], rows):
        with open(path, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file, delimiter=";")
            writer.writerow(header)
            writer.writerows(rows)

    def _sales_rows(self):
        for order in self._orders:
            yield [
                order.order_id,
                order.created_at.strftime("%Y-%m-%d %H:%M"),
                order.customer.username,
                order.product.sku,
                order.product.name,
                order.product.category.value,
                order.quantity,
                f"{order.product.final_price():.2f}",
                f"{order.total:.2f}",
                order.status.value,
            ]

    def _catalog_rows(self):
        for product in self._products:
            yield [
                product.sku,
                product.name,
                type(product).__name__,
                product.category.value,
                f"{product.price:.2f}",
                f"{product.discount_rate() * 100:.0f}%",
                f"{product.final_price():.2f}",
                product.stock,
                product.details(),
            ]

    def export_sales_csv(self, path: Path | None = None):
        target = path or self.report_path("sales_report.csv")
        self._write_csv(target, ["Замовлення", "Дата", "Покупець", "Артикул", "Товар", "Категорія",
                                 "Кількість", "Ціна за од., грн", "Сума, грн", "Статус"],
                        self._sales_rows())
        revenue = sum(order.total for order in self._orders)
        print(f"Звіт про продажі збережено: {self._relative(target)} (замовлень: {len(self._orders)}, виручка: {revenue:.2f} грн)")

    def export_catalog_csv(self, path: Path | None = None):
        target = path or self.report_path("catalog_report.csv")
        self._write_csv(target, ["Артикул", "Назва", "Клас", "Категорія", "Ціна, грн", "Знижка",
                                 "Кінцева ціна, грн", "Залишок", "Особливість"],
                        self._catalog_rows())
        print(f"Звіт про каталог збережено: {self._relative(target)} (товарів: {len(self._products)})")

    def save_backup(self, path: str | None = None):
        target = self._resolve(path or self._config.backup_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "wb") as file:
            pickle.dump({"products": self._products, "orders": self._orders}, file)
        print(f"[System] Резервну копію збережено: {self._relative(target)} "
              f"(товарів: {len(self._products)}, замовлень: {len(self._orders)})")

    @staticmethod
    def _is_valid_state(state) -> bool:
        return (isinstance(state, dict)
                and isinstance(state.get("products"), list) and isinstance(state.get("orders"), list)
                and all(isinstance(item, Product) for item in state["products"])
                and all(isinstance(item, Order) for item in state["orders"]))

    def load_backup(self, path: str | None = None) -> bool:
        source = self._resolve(path or self._config.backup_path)
        try:
            with open(source, "rb") as file:
                state = pickle.load(file)
        except FileNotFoundError:
            print(f"[System] Резервну копію {self._relative(source)} не знайдено")
            return False
        except (pickle.UnpicklingError, EOFError, AttributeError, ImportError) as error:
            raise ValueError(f"Файл резервної копії пошкоджено: {error}") from error
        if not self._is_valid_state(state):
            raise ValueError("Резервна копія має неправильну структуру!")
        self._products = state["products"]
        self._orders = state["orders"]
        Order.sync_counter(self._orders)
        print(f"[System] Відновлено з {self._relative(source)}: товарів {len(self._products)}, замовлень {len(self._orders)}")
        return True


class Checkout:
    def __init__(self, store: StoreManager, customer: Customer, cart: ShoppingCart,
                 timeout_seconds: float = 900):
        is_number = isinstance(timeout_seconds, (int, float)) and not isinstance(timeout_seconds, bool)
        if not is_number or timeout_seconds <= 0:
            raise ValueError("Ліміт часу має бути додатним числом секунд!")
        self._store = store
        self._customer = customer
        self._cart = cart
        self._timeout_seconds = timeout_seconds
        self._started_at = 0.0
        self._orders: list[Order] = []

    @property
    def orders(self) -> list[Order]:
        return list(self._orders)

    def __enter__(self):
        self._started_at = time.monotonic()
        return self

    def place_orders(self):
        for product, quantity in self._cart.lines():
            order = Order(self._customer, product, quantity)
            product.stock -= quantity
            self._orders.append(order)

    def _release_stock(self, status: OrderStatus):
        for order in self._orders:
            order.product.stock += order.quantity
            order.status = status

    def __exit__(self, exc_type, exc_value, traceback):
        elapsed = time.monotonic() - self._started_at
        if exc_type is not None:
            self._release_stock(OrderStatus.CANCELLED)
            print(f"[Checkout] Помилка ({exc_value}) Залишки відновлено, замовлення скасовано")
        elif elapsed > self._timeout_seconds:
            self._release_stock(OrderStatus.EXPIRED)
            print(f"[Checkout] Час вичерпано ({elapsed:.1f} с > {self._timeout_seconds} с). "
                  f"Залишки відновлено, замовлення прострочено")
        else:
            for order in self._orders:
                order.status = OrderStatus.PAID
            self._store.add_orders(self._orders)
            print(f"[Checkout] Оформлено замовлень: {len(self._orders)}")
        return False