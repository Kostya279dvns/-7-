import sys
from datetime import datetime
from pathlib import Path

from store_system import (Checkout, Clothing, Customer, Electronics, FoodProduct,
                          ShoppingCart, StoreManager)

CONFIG_PATH = Path(__file__).with_name("config.json")
PRODUCT_KINDS = ("1", "2", "3")
MENU = (
    "1. Показати всі товари",
    "2. Додати товар",
    "3. Знайти товар за артикулом",
    "4. Оформити замовлення",
    "5. Показати замовлення",
    "6. Товари з малим залишком",
    "7. Зберегти стан системи (pickle)",
    "8. Експортувати звіти (CSV)",
    "0. Вихід із програми",
)


def read_text(prompt: str) -> str:
    value = input(prompt).strip()
    if not value:
        raise ValueError("Поле не може бути порожнім!")
    return value


def read_number(prompt: str, kind: type):
    raw = read_text(prompt).replace(",", ".")
    try:
        return kind(raw)
    except ValueError:
        label = "цілим числом" if kind is int else "числом"
        raise ValueError(f"«{raw}» не є {label}!") from None


def read_date(prompt: str):
    raw = read_text(prompt)
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"«{raw}» не відповідає формату РРРР-ММ-ДД!") from None


def show_menu(store_name: str):
    line = "=" * 40
    print(f"\n{line}\n ГОЛОВНЕ МЕНЮ: {store_name}\n{line}")
    print("\n".join(MENU))
    print(line)


def add_product(store: StoreManager):
    kind = read_text("Тип товару (1 — електроніка, 2 — одяг, 3 — харчовий): ")
    if kind not in PRODUCT_KINDS:
        raise ValueError("Невідомий тип товару, оберіть 1, 2 або 3!")
    sku = read_text("Артикул: ")
    name = read_text("Назва: ")
    price = read_number("Ціна, грн: ", float)
    stock = read_number("Залишок на складі: ", int)
    match kind:
        case "1":
            product = Electronics(sku, name, price, stock, read_number("Гарантія, міс.: ", int))
        case "2":
            product = Clothing(sku, name, price, stock, read_text("Розмір (XS, S, M, L, XL): ").upper())
        case _:
            product = FoodProduct(sku, name, price, stock, read_date("Придатний до (РРРР-ММ-ДД): "))
    store.add_product(product)


def place_order(store: StoreManager):
    customer = Customer(read_text("Ім'я покупця: "), read_text("Email: "), read_text("Місто: "))
    sku = read_text("Артикул товару: ")
    quantity = read_number("Кількість: ", int)
    cart = ShoppingCart()
    cart.add(store[sku], quantity)
    with Checkout(store, customer, cart) as checkout:
        checkout.place_orders()
    for order in checkout.orders:
        print(order)


def show_orders(store: StoreManager):
    if not store.orders:
        print("[Info] Замовлень ще немає.")
    for order in store.orders:
        print(order)


def show_low_stock(store: StoreManager):
    threshold = read_number("Показати товари із залишком менше ніж: ", int)
    products = list(store.low_stock(threshold))
    if not products:
        print("[Info] Таких товарів немає.")
    for product in products:
        print(product.get_info())


def export_reports(store: StoreManager):
    store.export_catalog_csv()
    store.export_sales_csv()


def run_menu(store: StoreManager):
    while True:
        show_menu(store.config.store_name)
        try:
            choice = input("Оберіть дію: ").strip()
            match choice:
                case "1":
                    store.show_all()
                case "2":
                    add_product(store)
                case "3":
                    print(store[read_text("Артикул: ")].get_info())
                case "4":
                    place_order(store)
                case "5":
                    show_orders(store)
                case "6":
                    show_low_stock(store)
                case "7":
                    store.save_backup()
                case "8":
                    export_reports(store)
                case "0":
                    store.save_backup()
                    print("\nЗавершення роботи. Стан збережено автоматично. Дякуємо!")
                    return
                case _:
                    print("[Warning] Невідома команда! Оберіть пункт від 0 до 8.")
        except ValueError as error:
            print(f"\n[Помилка введення даних]: {error}")
            print("Спробуйте виконати дію знову: система продовжує роботу.")
        except KeyError as error:
            print(f"\n[Помилка пошуку]: {error.args[0]}")
        except (EOFError, KeyboardInterrupt):
            store.save_backup()
            print("\nВвід перервано. Стан збережено автоматично.")
            return
        except Exception as error:
            print(f"\n[Критична помилка інтерфейсу]: {error}")


def main():
    try:
        store = StoreManager(CONFIG_PATH)
        store.load_backup()
    except (OSError, ValueError) as error:
        sys.exit(f"[Помилка запуску] {error}")
    print(f"Ласкаво просимо до {store.config.store_name}!")
    run_menu(store)


if __name__ == "__main__":
    main()