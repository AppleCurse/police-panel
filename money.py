import re
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")
MAX_AMOUNT = Decimal("999999999999.99")


def parse_money(value: str | int | Decimal) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValueError("Tutar metin, tam sayı veya Decimal olmalıdır.")
    if isinstance(value, Decimal):
        if not value.is_finite() or value < 0:
            raise ValueError("Tutar sonlu ve negatif olmayan bir sayı olmalıdır.")
        if value > MAX_AMOUNT:
            raise ValueError("Tutar 999.999.999.999,99 TL değerini aşamaz.")
        rounded = value.quantize(CENT)
        if value != rounded:
            raise ValueError("Tutar en fazla iki ondalık basamak içerebilir.")
        return rounded
    text = str(value).strip()
    if not text or len(text) > 40:
        raise ValueError("Tutar boş olamaz ve en fazla 40 karakter olabilir.")
    text = re.sub(r"\s*(?:TL|TRY|₺)$", "", text, flags=re.IGNORECASE).strip()
    text = text.replace(" ", " ").replace(" ", " ")

    # Nokta binlik ayırıcıdır; gruplama yoksa 1234.50 biçimi de kabul edilir.
    integer = r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]{1,3}(?: [0-9]{3})+)"
    if re.fullmatch(integer + r",[0-9]{1,2}", text):
        normalized = text.replace(".", "").replace(" ", "").replace(",", ".")
    elif re.fullmatch(integer, text):
        normalized = text.replace(".", "").replace(" ", "")
    elif re.fullmatch(r"[0-9]+\.[0-9]{1,2}", text):
        normalized = text
    else:
        raise ValueError("Geçerli bir tutar girin: 2500000, 2.500.000,50 veya 2500000.50. Negatif tutar kabul edilmez.")

    amount = Decimal(normalized)
    if amount > MAX_AMOUNT:
        raise ValueError("Tutar 999.999.999.999,99 TL değerini aşamaz.")
    return amount.quantize(CENT)


def parse_rate(value: str | Decimal) -> Decimal:
    text = str(value).strip().replace(",", ".")
    if len(text) > 12 or not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,4})?", text):
        raise ValueError("Prim oranı 0 ile 100 arasında, en fazla dört ondalıklı bir sayı olmalıdır.")
    rate = Decimal(text)
    if not 0 <= rate <= 100:
        raise ValueError("Prim oranı 0 ile 100 arasında olmalıdır.")
    return rate


def decimal_string(value: Decimal) -> str:
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def calculate_premium(amount: Decimal, rate: Decimal) -> Decimal:
    return (amount * rate / 100).quantize(CENT, rounding=ROUND_HALF_UP)


def sayi_yaziya(n: int) -> str:
    if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n < 1_000_000_000_000_000:
        raise ValueError("Yazıya çevrilecek sayı 0 ile 999.999.999.999.999 arasında bir tam sayı olmalıdır.")
    if n == 0:
        return "Sıfır"
    birler = ["", "Bir", "İki", "Üç", "Dört", "Beş", "Altı", "Yedi", "Sekiz", "Dokuz"]
    onlar = ["", "On", "Yirmi", "Otuz", "Kırk", "Elli", "Altmış", "Yetmiş", "Seksen", "Doksan"]
    binler = ["", "Bin", "Milyon", "Milyar", "Trilyon"]

    def uclu(val: int) -> str:
        y, o, b = val // 100, (val % 100) // 10, val % 10
        parts = []
        if y == 1:
            parts.append("Yüz")
        elif y > 1:
            parts.append(birler[y] + " Yüz")
        if o:
            parts.append(onlar[o])
        if b:
            parts.append(birler[b])
        return " ".join(parts)

    gruplar = []
    idx = 0
    while n > 0:
        g = n % 1000
        if g:
            if idx == 1 and g == 1:
                gruplar.append("Bin")
            else:
                gruplar.append((uclu(g) + " " + binler[idx]).strip())
        n //= 1000
        idx += 1
    return " ".join(reversed(gruplar))


def format_tutar(value: str | int | Decimal) -> tuple[str, str]:
    amount = parse_money(value)
    formatted = format(amount, ",.2f").translate(str.maketrans({",": ".", ".": ","})) + " TL"
    lira = int(amount)
    kurus = int((amount - lira) * 100)
    words = sayi_yaziya(lira) + " Türk Lirası"
    if kurus:
        words += " " + sayi_yaziya(kurus) + " Kuruş"
    return formatted, words
