"""Demo data. Everything financial is flagged is_demo and priced by the real pricing engine."""
import random
import sys
import uuid
from datetime import datetime, timedelta, time
from types import SimpleNamespace
from werkzeug.security import generate_password_hash
from . import db, pricing
from .reservations import TOTALS, new_reference
from .util import money, to_plain

T = lambda en, fr, ar: {"en": en, "fr": fr, "ar": ar}
def L(fr, ar):   # translations as (name, description) pairs
    return {"fr": {"name": fr[0], "description": fr[1]}, "ar": {"name": ar[0], "description": ar[1]}}

CATEGORIES = [
 ("standard-room", "Standard Room", "A calm, well-proportioned room with a queen bed, garden light and everything you need for a restful stay.", ["room-standard", "room-detail-1"], ["Air conditioning", "Free Wi-Fi", "Flat-screen TV", "Rain shower", "Safe"], 2, "1 queen bed", 1, 22, 120, False, 7,
  L(("Chambre Standard", "Une chambre paisible avec lit queen-size, vue sur le jardin et tout le nécessaire pour un séjour reposant."), ("غرفة قياسية", "غرفة هادئة بسرير كوين وإطلالة على الحديقة وكل ما تحتاجه لإقامة مريحة."))),
 ("superior-room", "Superior Room", "More space, a king bed and a writing desk, with warm evening light and views over the courtyard.", ["room-superior", "room-detail-2"], ["Air conditioning", "Free Wi-Fi", "Flat-screen TV", "Minibar", "Writing desk", "Safe"], 3, "1 king bed", 1, 28, 165, True, 5,
  L(("Chambre Supérieure", "Plus d'espace, un lit king-size et un bureau, avec vue sur la cour intérieure."), ("غرفة سوبيريور", "مساحة أكبر وسرير كينغ ومكتب، مع إطلالة على الفناء الداخلي."))),
 ("deluxe-room", "Deluxe Room", "White linen, high ceilings and a wide bed facing the light. Our most requested room for couples.", ["room-deluxe", "room-detail-1"], ["Sea-facing window", "Free Wi-Fi", "Flat-screen TV", "Minibar", "Coffee machine", "Bathrobes"], 3, "1 king bed", 1, 34, 220, True, 4,
  L(("Chambre Deluxe", "Linge blanc, hauts plafonds et grand lit face à la lumière. Notre chambre préférée des couples."), ("غرفة ديلوكس", "بياضات ناصعة وأسقف عالية وسرير واسع يواجه الضوء. الغرفة المفضلة لدى الأزواج."))),
 ("executive-room", "Executive Room", "A corner room with a sitting area and full-size desk, made for longer stays and working trips.", ["room-executive", "room-superior"], ["Sitting area", "Full-size desk", "Free Wi-Fi", "Coffee machine", "Minibar", "Pressing on arrival"], 3, "1 king bed", 1, 38, 275, False, 3,
  L(("Chambre Exécutive", "Une chambre d'angle avec coin salon et grand bureau, idéale pour les longs séjours et les voyages d'affaires."), ("غرفة تنفيذية", "غرفة زاوية مع ركن جلوس ومكتب كبير، مثالية للإقامات الطويلة ورحلات العمل."))),
 ("junior-suite", "Junior Suite", "A classic suite with a generous sofa corner, tall windows and a separate dressing area.", ["room-junior", "room-detail-1"], ["Living corner", "Dressing area", "Bathtub", "Free Wi-Fi", "Minibar", "Bathrobes"], 4, "1 king bed, 1 sofa bed", 2, 48, 360, True, 2,
  L(("Suite Junior", "Une suite classique avec coin canapé, grandes fenêtres et dressing séparé."), ("جناح جونيور", "جناح كلاسيكي مع ركن أريكة ونوافذ عالية ومنطقة ملابس منفصلة."))),
 ("family-room", "Family Room", "Room for everyone: a king bed, two singles and a terrace, close to the pool and gardens.", ["room-family", "room-detail-2"], ["Terrace", "Two singles", "Free Wi-Fi", "Flat-screen TV", "Fridge", "Baby cot on request"], 5, "1 king bed, 2 single beds", 3, 46, 295, True, 2,
  L(("Chambre Familiale", "De la place pour tous : un lit king-size, deux lits simples et une terrasse, près de la piscine."), ("غرفة عائلية", "مساحة للجميع: سرير كينغ وسريران مفردان وشرفة، بالقرب من المسبح والحدائق."))),
 ("presidential-suite", "Presidential Suite", "Our largest suite: a full living room, a glass bathroom and open views on two sides.", ["room-presidential", "room-deluxe"], ["Living room", "Glass bathroom", "Panoramic views", "Private check-in", "Coffee machine", "Daily fruit"], 4, "1 king bed, 1 sofa bed", 2, 95, 780, False, 1,
  L(("Suite Présidentielle", "Notre plus grande suite : un vrai salon, une salle de bains vitrée et des vues dégagées sur deux côtés."), ("الجناح الرئاسي", "أكبر أجنحتنا: غرفة معيشة كاملة وحمام زجاجي وإطلالات مفتوحة من جهتين."))),
]
MEALS = [
 ("RO", "Room Only", "Your room, without meals.", [], 0, 0, L(("Chambre seule", "Votre chambre, sans repas."), ("غرفة فقط", "غرفتك بدون وجبات."))),
 ("BB", "Bed & Breakfast", "Buffet breakfast every morning.", ["Breakfast"], 15, 8, L(("Petit-déjeuner", "Buffet petit-déjeuner chaque matin."), ("إقامة مع فطور", "بوفيه فطور كل صباح."))),
 ("HB", "Half Board", "Breakfast and a three-course dinner.", ["Breakfast", "Dinner"], 35, 18, L(("Demi-pension", "Petit-déjeuner et dîner trois services."), ("نصف إقامة", "فطور وعشاء من ثلاثة أطباق."))),
 ("FB", "Full Board", "Breakfast, lunch and dinner.", ["Breakfast", "Lunch", "Dinner"], 55, 28, L(("Pension complète", "Petit-déjeuner, déjeuner et dîner."), ("إقامة كاملة", "فطور وغداء وعشاء."))),
 ("AI", "All Inclusive", "All meals, snacks and selected drinks from 10:00 to 23:00.", ["Breakfast", "Lunch", "Dinner", "Snacks", "Selected drinks"], 85, 42, L(("Tout compris", "Tous les repas, en-cas et une sélection de boissons de 10h à 23h."), ("شامل كلياً", "جميع الوجبات والوجبات الخفيفة ومشروبات مختارة من 10:00 إلى 23:00."))),
]
SERVICES = [
 ("Swimming pool access", "Outdoor pool and loungers, towels included.", "Waves", 0, "stay", 1, 0, L(("Accès piscine", "Piscine extérieure et transats, serviettes incluses."), ("دخول المسبح", "مسبح خارجي وكراسي استرخاء مع المناشف."))),
 ("Gym access", "Open daily from 06:00 to 22:00.", "Dumbbell", 0, "stay", 1, 0, L(("Accès salle de sport", "Ouverte tous les jours de 6h à 22h."), ("دخول الصالة الرياضية", "مفتوحة يومياً من 06:00 إلى 22:00."))),
 ("Spa and massage", "A 50-minute massage with hammam access.", "Flower2", 40, "unit", 6, 1, L(("Spa et massage", "Massage de 50 minutes avec accès au hammam."), ("سبا وتدليك", "تدليك لمدة 50 دقيقة مع دخول الحمام."))),
 ("Airport transfer", "Private car between the airport and the hotel, per trip.", "Car", 30, "unit", 4, 1, L(("Transfert aéroport", "Voiture privée entre l'aéroport et l'hôtel, par trajet."), ("نقل المطار", "سيارة خاصة بين المطار والفندق، لكل رحلة."))),
 ("Private parking", "A reserved, covered space.", "SquareParking", 8, "night", 2, 0, L(("Parking privé", "Une place couverte et réservée."), ("موقف خاص", "مكان مغطى ومحجوز."))),
 ("Laundry", "One bag, washed and returned within 24 hours.", "Shirt", 18, "unit", 5, 0, L(("Blanchisserie", "Un sac, lavé et rendu sous 24 heures."), ("غسيل الملابس", "حقيبة واحدة تُغسل وتُعاد خلال 24 ساعة."))),
 ("Room service", "Unlimited room service delivery, meals charged separately.", "BellRing", 12, "stay", 1, 0, L(("Service en chambre", "Livraison illimitée en chambre, repas facturés à part."), ("خدمة الغرف", "توصيل غير محدود إلى الغرفة، والوجبات تُحسب منفصلة."))),
 ("Restaurant table reservation", "A table held for you at dinner.", "UtensilsCrossed", 0, "stay", 1, 0, L(("Réservation au restaurant", "Une table réservée pour vous au dîner."), ("حجز طاولة في المطعم", "طاولة محجوزة لك وقت العشاء."))),
 ("Birthday arrangement", "Cake, flowers and a decorated room.", "Cake", 65, "unit", 1, 2, L(("Formule anniversaire", "Gâteau, fleurs et chambre décorée."), ("ترتيبات عيد ميلاد", "كعكة وزهور وغرفة مزينة."))),
 ("Extra bed", "A full-size extra bed, made up before arrival.", "BedSingle", 25, "night", 2, 0, L(("Lit supplémentaire", "Un vrai lit supplémentaire, préparé avant l'arrivée."), ("سرير إضافي", "سرير إضافي كامل يُجهز قبل الوصول."))),
 ("Guided excursion", "Half a day in the medina and Sidi Bou Said with a local guide.", "Map", 55, "person", 1, 2, L(("Excursion guidée", "Une demi-journée dans la médina et à Sidi Bou Saïd avec un guide local."), ("رحلة مع مرشد", "نصف يوم في المدينة العتيقة وسيدي بوسعيد مع مرشد محلي."))),
 ("Early check-in", "Your room from 10:00.", "Sunrise", 30, "stay", 1, 1, L(("Arrivée anticipée", "Votre chambre dès 10h."), ("وصول مبكر", "غرفتك ابتداءً من 10:00."))),
 ("Late check-out", "Keep your room until 16:00.", "Sunset", 35, "stay", 1, 1, L(("Départ tardif", "Gardez votre chambre jusqu'à 16h."), ("مغادرة متأخرة", "احتفظ بغرفتك حتى 16:00."))),
]
CONTENT = {
 "hero_title": T("A quieter side of the Mediterranean", "Une Méditerranée plus sereine", "الوجه الهادئ للمتوسط"),
 "hero_text": T("White walls, palm shade and the sea a short walk away.", "Murs blancs, ombre des palmiers et la mer à deux pas.", "جدران بيضاء وظلال النخيل والبحر على بُعد خطوات."),
 "intro_title": T("Twenty-four rooms, one garden, and time to enjoy both", "Vingt-quatre chambres, un jardin, et le temps d'en profiter", "أربع وعشرون غرفة وحديقة واحدة ووقت للاستمتاع بهما"),
 "intro_text": T("NUVORA is a small hotel in Gammarth, north of Tunis. Mornings start with breakfast under the palms, afternoons drift between the pool and the spa, and dinner is cooked with what the market offered that day. We keep the house small so that we can look after you properly.",
                 "NUVORA est un petit hôtel à Gammarth, au nord de Tunis. Les matinées commencent par un petit-déjeuner sous les palmiers, les après-midi se partagent entre la piscine et le spa, et le dîner suit le marché du jour. Nous gardons une maison à taille humaine pour bien prendre soin de vous.",
                 "نوفورا فندق صغير في قمرت شمال تونس. يبدأ الصباح بفطور تحت النخيل، وتمضي فترة ما بعد الظهر بين المسبح والسبا، ويُطهى العشاء مما قدمه السوق في ذلك اليوم. نحافظ على بيتنا صغيراً لنعتني بكم كما يجب."),
 "faqs": [
  {"q": T("When can I check in and out?", "Quels sont les horaires d'arrivée et de départ ?", "ما هي أوقات الوصول والمغادرة؟"), "a": T("Check-in starts at 14:00 and check-out is by 12:00. You can add early check-in or late check-out while booking.", "Arrivée à partir de 14h, départ avant 12h. Vous pouvez ajouter une arrivée anticipée ou un départ tardif à la réservation.", "الوصول من 14:00 والمغادرة قبل 12:00. يمكنك إضافة وصول مبكر أو مغادرة متأخرة عند الحجز.")},
  {"q": T("Is my booking confirmed immediately?", "Ma réservation est-elle confirmée immédiatement ?", "هل يُؤكد حجزي فوراً؟"), "a": T("Our team reviews every request and confirms it, usually the same day. You can follow it with your email and booking reference.", "Notre équipe examine chaque demande et la confirme, en général le jour même. Suivez-la avec votre e-mail et votre référence.", "يراجع فريقنا كل طلب ويؤكده عادة في اليوم نفسه. يمكنك متابعته ببريدك الإلكتروني ومرجع الحجز.")},
  {"q": T("How do I pay?", "Comment puis-je payer ?", "كيف أدفع؟"), "a": T("Pay at the hotel by cash or card, or by bank transfer. We never ask for card details on this website.", "Réglez à l'hôtel en espèces ou par carte, ou par virement. Nous ne demandons jamais vos données de carte sur ce site.", "ادفع في الفندق نقداً أو بالبطاقة، أو بتحويل مصرفي. لا نطلب بيانات البطاقة على هذا الموقع.")},
  {"q": T("Can I change my booking?", "Puis-je modifier ma réservation ?", "هل يمكنني تعديل حجزي؟"), "a": T("Yes. Open your booking, choose new details and send the request. We answer before anything changes.", "Oui. Ouvrez votre réservation, choisissez les nouveaux détails et envoyez la demande. Rien ne change avant notre réponse.", "نعم. افتح حجزك واختر التفاصيل الجديدة وأرسل الطلب. لن يتغير شيء قبل ردنا.")}]}

STAFF = [("Amira Ben Salah", "Front desk lead", "reception"), ("Karim Trabelsi", "Receptionist", "reception"), ("Ines Gharbi", "Night receptionist", "reception"), ("Salma Jaziri", "Head housekeeper", "housekeeping"), ("Mouna Ayari", "Housekeeper", "housekeeping"),
 ("Rim Chebbi", "Housekeeper", "housekeeping"), ("Yassine Mejri", "Restaurant supervisor", "restaurant"), ("Nour Hamdi", "Waiter", "restaurant"), ("Oussama Dridi", "Waiter", "restaurant"), ("Hatem Bouazizi", "Head chef", "kitchen"),
 ("Leila Mansour", "Pastry chef", "kitchen"), ("Fares Khelifi", "Kitchen assistant", "kitchen"), ("Slim Ferchichi", "Maintenance technician", "maintenance"), ("Anis Zouari", "Pool and garden", "maintenance"), ("Walid Toumi", "Security officer", "security"), ("Hela Karoui", "Operations assistant", "management")]
GUESTS = [("Claire Fontaine", "France"), ("Marco Bellini", "Italy"), ("Sofia Rahmani", "Tunisia"), ("Jonas Weber", "Germany"), ("Emily Carter", "United Kingdom"), ("Youssef Haddad", "Algeria"), ("Lucía Navarro", "Spain"), ("Ahmed Al Mansouri", "United Arab Emirates"),
 ("Hanna Lindqvist", "Sweden"), ("Thomas Dubois", "Belgium"), ("Meriem Slimani", "Tunisia"), ("Pieter de Vries", "Netherlands"), ("Giulia Conti", "Italy"), ("Nadia El Fassi", "Morocco"), ("Olivier Martin", "France"), ("Katarina Novak", "Czechia"),
 ("Bilel Sassi", "Tunisia"), ("Anna Kowalska", "Poland"), ("David Morgan", "United Kingdom"), ("ليلى الشريف", "Libya"), ("Julien Moreau", "France"), ("Sarra Khemiri", "Tunisia"), ("Lukas Steiner", "Austria"), ("Isabel Costa", "Portugal")]
REVIEWS = [(5, "The kind of quiet we needed", "Breakfast under the palms, helpful staff and a room that was spotless every day. We already want to come back."), (5, "Beautiful rooms", "The suite was bright and calm, and dinner was the best meal of our trip."), (4, "Great location", "Close to Sidi Bou Said and the beach. The pool gets busy around noon, otherwise perfect."),
 (5, "Attention to detail", "They changed our dates without any fuss and had flowers waiting for my wife's birthday."), (4, "Good for families", "The family room has plenty of space and the kids loved the garden."), (5, "Merci pour l'accueil", "Une équipe attentive, un petit-déjeuner généreux et un spa très agréable.")]
MONTHLY = [("food_supplies", 6200, "Restaurant supplies", "Marché de Gros Tunis"), ("salaries", 21500, "Staff salaries", None), ("utilities", 2900, "Electricity and water", "STEG / SONEDE"), ("cleaning_products", 780, "Cleaning products", "ProNet"),
 ("pool_maintenance", 620, "Pool treatment and service", "AquaService"), ("laundry", 940, "Linen laundry", "Blanchisserie du Lac"), ("maintenance", 1100, "Repairs and spare parts", None), ("transportation", 520, "Transfers and fuel", None)]

def ins(table, rows):
    if rows:
        db.insert_many(table, rows)

def run(demo=True):
    """Fill an empty database: the hotel catalogue, plus demo accounts, bookings and money when demo is true."""
    if db.val("select count(*) from room_categories"):
        sys.exit("The database already has data. Demo data is only added to an empty database.")
    rng, today = random.Random(7), db.today()
    d = lambda n: today + timedelta(days=n)
    at = lambda day, h=10: datetime.combine(day, time(h, rng.randrange(60)), db.TZ)
    year = today.year if today.month < 9 else today.year + 1
    for k, v in {"hotel": {"name": "NUVORA", "address": "Avenue Taïeb Mhiri, Gammarth, Tunis", "phone": "+216 71 000 000", "email": "reservations@nuvora.example", "currency": "TND", "tax_id": "", "map_url": "https://www.openstreetmap.org/search?query=Gammarth%20Tunis", "check_in_time": "14:00", "check_out_time": "12:00"},
                 "booking_rules": {"min_nights": 1, "max_nights": 30, "max_advance_days": 365}, "cancellation_policy": {"free_days": 3, "late_fee_percent": 50}, "content": CONTENT, "demo_mode": demo}.items():
        db.run("insert into settings(key, value) values (%s, %s)", [k, db.Jsonb(v)])
    # accounts
    users = {}
    if demo:
        for key, email, name, role, pw in (("admin", "admin@nuvora.example", "Nadia Ferjani", "admin", "Nuvora-Admin-2026"), ("manager", "manager@nuvora.example", "Sami Belhadj", "manager", "Nuvora-Manager-2026"), ("client", "client@nuvora.example", "Claire Fontaine", "client", "Nuvora-Client-2026")):
            users[key] = db.insert("users", {"email": email, "full_name": name, "role": role, "password_hash": generate_password_hash(pw), "phone": "+216 20 000 000"})
        db.insert("managers", {"user_id": users["manager"]["id"], "job_title": "Hotel manager", "created_by": users["admin"]["id"]})
    # catalogue
    cats, rooms = [], []
    for n, (slug, name, desc, imgs, am, occ, beds, bc, size, price, feat, qty, i18n) in enumerate(CATEGORIES):
        c = db.insert("room_categories", {"slug": slug, "name": name, "description": desc, "images": [f"/images/{i}.webp" for i in imgs], "amenities": am, "max_occupancy": occ, "beds": beds, "bed_count": bc, "size_m2": size, "base_price": price, "featured": feat, "sort": n, "i18n": i18n})
        cats.append(c)
        for k in range(qty):
            rooms.append({"id": str(uuid.uuid4()), "number": f"{n // 3 + 1}{(n % 3) * 7 + k + 1:02d}", "floor": n // 3 + 1, "category_id": c["id"]})
    ins("rooms", rooms)
    meals = [db.insert("meal_plans", {"code": c, "name": n, "description": x, "includes": inc, "price_adult": a, "price_child": ch, "sort": i, "i18n": t}) for i, (c, n, x, inc, a, ch, t) in enumerate(MEALS)]
    svcs = [db.insert("services", {"code": n.lower().replace(" ", "-"), "name": n, "description": x, "icon": ic, "price": p, "unit": u, "max_quantity": mq, "min_notice_days": nd, "sort": i, "i18n": t}) for i, (n, x, ic, p, u, mq, nd, t) in enumerate(SERVICES)]
    ins("seasonal_rates", [
        {"name": "Weekend", "kind": "weekend", "start_date": None, "end_date": None, "weekdays": [5, 6], "adjust_type": "percent", "value": 10, "priority": 1},
        {"name": "High season", "kind": "high_season", "start_date": today.replace(year=year, month=7, day=1), "end_date": today.replace(year=year, month=8, day=31), "weekdays": [], "adjust_type": "percent", "value": 30, "priority": 5},
        {"name": "Low season", "kind": "low_season", "start_date": today.replace(year=today.year + (today.month > 2), month=1, day=10), "end_date": today.replace(year=today.year + (today.month > 2), month=2, day=28), "weekdays": [], "adjust_type": "percent", "value": -15, "priority": 5},
        {"name": "New Year", "kind": "holiday", "start_date": today.replace(month=12, day=29), "end_date": today.replace(year=today.year + 1, month=1, day=2), "weekdays": [], "adjust_type": "percent", "value": 40, "priority": 10}])
    ins("taxes", [{"name": "VAT", "type": "percent", "value": 7}, {"name": "City tax", "type": "person_night", "value": 3}])
    promo = db.insert("promo_codes", {"code": "WINTER20", "type": "percent", "value": 20, "starts_on": d(-20), "ends_on": d(60), "min_nights": 2, "max_uses": 200, "per_client_limit": 1})
    db.insert("promo_codes", {"code": "WELCOME40", "type": "fixed", "value": 40, "min_total": 400, "per_client_limit": 1})
    db.insert("promotions", {"kind": "popup", "template": "split", "title": "Winter by the sea", "description": "Enjoy 20% off stays of two nights or more. Use the code when you book.", "image": "/images/night.webp", "discount_percent": 20, "promo_code_id": promo["id"], "cta_label": "Choose your room", "cta_url": "/rooms", "placement": "home", "starts_on": d(-20), "ends_on": d(60), "active": True,
        "i18n": {"fr": {"title": "L'hiver au bord de la mer", "description": "Profitez de 20 % de réduction dès deux nuits. Utilisez le code à la réservation."}, "ar": {"title": "الشتاء على شاطئ البحر", "description": "خصم 20% على الإقامات من ليلتين أو أكثر. استخدم الرمز عند الحجز."}}})
    db.insert("promotions", {"kind": "banner", "template": "midnight", "title": "Book direct", "description": "Free cancellation up to 3 days before arrival on every booking made here.", "cta_label": "Book your stay", "cta_url": "/book", "placement": "home", "active": True,
        "i18n": {"fr": {"title": "Réservez en direct", "description": "Annulation gratuite jusqu'à 3 jours avant l'arrivée pour toute réservation faite ici."}, "ar": {"title": "احجز مباشرة", "description": "إلغاء مجاني حتى 3 أيام قبل الوصول لكل حجز يتم هنا."}}})
    if not demo:
        print("Hotel catalogue ready: rooms, prices, meal plans, services and page texts.")
        return
    # guests and bookings
    clients = []
    for i, (name, country) in enumerate(GUESTS):
        clients.append({"id": str(uuid.uuid4()), "user_id": users["client"]["id"] if i == 0 else None, "full_name": name, "email": "client@nuvora.example" if i == 0 else f"guest{i:02d}@nuvora.example", "phone": f"+216 2{i:01d} {rng.randrange(100, 999)} {rng.randrange(100, 999)}"[:16], "country": country, "created_at": at(d(-rng.randrange(150, 200)))})
    ins("clients", clients)
    cache = {}
    def cached(sql, params=None):
        k = (sql, str(params))
        return cache.setdefault(k, db.q(sql, params))
    real, pricing.db = pricing.db, SimpleNamespace(q=cached, one=db.one, val=db.val, today=db.today, setting=db.setting)
    busy = {r["id"]: [] for r in rooms}
    out = {k: [] for k in ("reservations", "reservation_items", "reservation_item_services", "room_assignments", "payments", "reviews", "audit_logs")}
    def book(start, n, status, client=None, promo_id=None):
        cat = rng.choices(cats, [6, 6, 5, 3, 3, 3, 1])[0]
        end = start + timedelta(days=n)
        free = [r for r in rooms if r["category_id"] == cat["id"] and all(b <= start or a >= end for a, b in busy[r["id"]])]
        if not free:
            return
        guests = rng.randint(1, cat["max_occupancy"]); adults = max(1, min(2, guests)) if guests < 5 else 3
        chosen = [{"service_id": str(s["id"]), "quantity": rng.randint(1, min(2, s["max_quantity"]))} for s in rng.sample(svcs, rng.choice([0, 1, 2, 2, 3]))]
        q = pricing.quote([{"category_id": str(cat["id"]), "check_in": start.isoformat(), "check_out": end.isoformat(), "adults": adults, "children": guests - adults, "quantity": 1,
                            "meal_plan_id": str(rng.choices(meals, [2, 5, 4, 2, 1])[0]["id"]), "services": chosen}], promo_id=promo_id, strict=False)
        c = client or rng.choice(clients[1:])
        created = at(min(start - timedelta(days=rng.randint(3, 25)), d(-rng.randrange(0, 3))), rng.randrange(8, 20))
        rid, paid = str(uuid.uuid4()), money(0)
        it, live = q["items"][0], status in ("confirmed", "completed")
        inhouse = status == "confirmed" and start < today
        pays = []
        if live:
            if status == "completed" or inhouse:
                dep = money(q["total"] * 3 / 10)
                pays = [("deposit", dep, max(created.date(), start - timedelta(days=5)))]
                if rng.random() > (.04 if status == "completed" else .6):
                    pays.append(("payment", q["total"] - dep, end if status == "completed" else start))
            elif rng.random() < .55:
                pays = [("deposit", money(q["total"] * 3 / 10), created.date())]
        elif status == "cancelled" and rng.random() < .4:
            amt = money(q["total"] * 3 / 10); pays = [("deposit", amt, created.date()), ("refund", amt, min(today, start))]
        paid = sum((a if k != "refund" else -a for k, a, _ in pays), money(0))
        ps = "refunded" if any(k == "refund" for k, *_ in pays) else "unpaid" if not paid else "paid" if paid >= q["total"] else "partial"
        ref = new_reference()
        out["reservations"].append({k: to_plain(q[k]) if k == "tax_lines" else q[k] for k in TOTALS} | {"id": rid, "reference": ref, "client_id": c["id"], "user_id": c["user_id"], "status": status, "contact_name": c["full_name"], "contact_email": c["email"], "contact_phone": c["phone"], "contact_country": c["country"],
            "special_requests": rng.choice([None, None, None, "A quiet room if possible, please.", "We arrive late in the evening.", "One guest is vegetarian.", "Feather-free pillows, please."]), "arrival_time": rng.choice([None, "15:00", "18:30", "21:00"]), "payment_status": ps, "original_request": to_plain(q),
            "decision_reason": {"cancelled": "Change of travel plans", "rejected": "The hotel is full on these dates."}.get(status), "cancelled_by": "client" if status == "cancelled" else None, "cancellation_fee": money(0) if status == "cancelled" else None,
            "checked_in_at": at(start, 15) if status == "completed" or inhouse else None, "checked_out_at": at(end, 11) if status == "completed" else None, "is_demo": True, "created_at": created, "updated_at": created})
        iid = str(uuid.uuid4())
        out["reservation_items"].append({k: it[k] for k in ("category_id", "check_in", "check_out", "adults", "children", "quantity", "meal_plan_id", "room_total", "meal_total", "service_total", "total")} | {"id": iid, "reservation_id": rid, "lines": to_plain(it["lines"])})
        out["reservation_item_services"] += [{"item_id": iid, **{k: s[k] for k in ("service_id", "quantity", "unit_price", "total")}} for s in it["services"]]
        if live:
            room = free[0]; busy[room["id"]].append((start, end))
            out["room_assignments"].append({"item_id": iid, "room_id": room["id"], "stay": f"[{start},{end})"})
        for k, a, day in pays:
            out["payments"].append({"reservation_id": rid, "kind": k, "method": rng.choice(["cash", "card", "card", "bank_transfer"]), "amount": a, "paid_on": min(day, today), "is_demo": True, "recorded_by": users["manager"]["id"]})
        if status == "completed" and len(out["reviews"]) < 9 and rng.random() < .35 and c["full_name"][0] < "z":
            n_ = len(out["reviews"]); rt, ti, bo = REVIEWS[n_ % 6]
            if n_ < 6 or n_ == 8:
                out["reviews"].append({"reservation_id": rid, "author_name": c["full_name"], "rating": rt, "title": ti, "body": bo, "status": "approved" if n_ < 5 else "pending", "is_demo": True, "created_at": at(end)})
        out["audit_logs"].append({"user_id": None, "user_label": f"{c['full_name']} (guest)", "role": "guest", "action": "create", "entity": "reservation", "entity_id": rid, "entity_label": ref, "after": to_plain({"total": q["total"], "arrival": start, "departure": end}), "created_at": created})
        if live:
            out["audit_logs"].append({"user_id": users["manager"]["id"], "user_label": "Sami Belhadj (manager@nuvora.example)", "role": "manager", "action": "confirm", "entity": "reservation", "entity_id": rid, "entity_label": ref, "after": {"status": "confirmed"}, "created_at": created + timedelta(minutes=50)})
        return True
    me = clients[0]
    book(d(-62), 4, "completed", me); book(d(21), 3, "confirmed", me); book(d(48), 5, "pending", me)
    for _ in range(330):
        off = rng.randint(-178, -2); n = rng.choices([1, 2, 3, 4, 5, 7], [1, 3, 5, 4, 2, 2])[0]
        if off + n <= 0:
            book(d(off), n, rng.choices(["completed", "cancelled", "rejected"], [90, 7, 3])[0])
    for _ in range(9): book(d(-rng.randint(1, 2)), rng.randint(3, 5), "confirmed")
    for _ in range(4): book(today, rng.randint(2, 4), "confirmed")
    for _ in range(30): book(d(rng.randint(1, 40)), rng.randint(2, 6), "confirmed", promo_id=rng.choice([None, None, promo["id"]]))
    for _ in range(7): book(d(rng.randint(5, 50)), rng.randint(2, 5), "pending")
    for _ in range(2): book(d(rng.randint(8, 40)), rng.randint(2, 4), "under_review")
    pricing.db = real
    out["audit_logs"].sort(key=lambda r: r["created_at"])
    for t, rows in out.items():
        ins(t, rows)
    # expenses, scaled for the current partial month
    exp, first = [], today.replace(day=1)
    for m in range(6):
        for cat, amt, desc, vendor in MONTHLY:
            parts = 1 if cat in ("salaries", "utilities") else 3
            for p in range(parts):
                day = first + timedelta(days=min(27, 24 if cat == "salaries" else 4 + p * 9))
                if day <= today:
                    exp.append({"category": cat, "amount": money(amt * rng.uniform(.88, 1.12) / parts), "spent_on": day, "description": desc, "vendor": vendor, "is_demo": True, "created_by": users["admin"]["id"]})
        first = (first - timedelta(days=1)).replace(day=1)
    ins("expenses", exp)
    # staff and attendance
    emps = [{"id": str(uuid.uuid4()), "code": f"EMP-{i + 1:03d}", "full_name": n, "position": p, "department": dep, "email": f"{n.split()[0].lower()}@nuvora.example", "phone": f"+216 5{i % 10} {rng.randrange(100, 999)} {rng.randrange(100, 999)}", "hired_on": d(-rng.randint(200, 1800))} for i, (n, p, dep) in enumerate(STAFF)]
    ins("employees", emps)
    absences = [(4, "medical", -33, -29, "approved", True, "Flu, medical certificate requested", None), (8, "annual_leave", -50, -43, "approved", True, None, None), (11, "administrative", -12, -11, "approved", False, "No document provided", None), (6, "medical", -3, 2, "pending", False, "Back pain", 2), (14, "annual_leave", 9, 16, "pending", False, "Family trip", None)]
    recs = [{"id": str(uuid.uuid4()), "employee_id": emps[i]["id"], "type": t, "start_date": d(a), "return_date": d(b), "approval": ap, "justified": j, "reason": why, "document_deadline": d(dl) if dl else None, "decided_by": users["manager"]["id"] if ap == "approved" else None, "decided_at": at(d(a)) if ap == "approved" else None, "created_by": users["manager"]["id"]} for i, t, a, b, ap, j, why, dl in absences]
    ins("absence_records", recs)
    att = []
    for off in range(-75, 0):
        day = d(off)
        if day.isoweekday() == 7:
            continue
        for e in emps:
            rec = next((r for r in recs if r["employee_id"] == e["id"] and r["start_date"] <= day < r["return_date"]), None)
            x = rng.random(); late, early = x < .045, .045 <= x < .065
            status = ("leave" if rec["type"] == "annual_leave" else "absent") if rec else "absent" if x > .985 else "present"
            ok = status == "present"
            att.append({"employee_id": e["id"], "day": day, "status": status, "check_in": (time(8, rng.randrange(20, 55)) if late else time(7, rng.randrange(40, 60))) if ok else None, "check_out": time(14 if early else 16, rng.randrange(60)) if ok else None, "late": ok and late, "left_early": ok and early, "absence_id": rec["id"] if rec and rec["approval"] == "approved" else None, "recorded_by": users["manager"]["id"]})
    ins("attendance", att)
    ins("inventory_items", [{"name": n, "category": c, "unit": u, "quantity": q, "min_quantity": m} for n, c, u, q, m in [("Coffee beans", "restaurant", "kg", 18, 8), ("Olive oil", "restaurant", "L", 42, 15), ("Mineral water 1L", "restaurant", "bottles", 210, 120), ("Bath towels", "amenities", "pcs", 160, 80), ("Shampoo 30 ml", "amenities", "pcs", 95, 150), ("Floor cleaner", "cleaning", "L", 24, 10), ("Pool chlorine", "maintenance", "kg", 6, 8), ("Light bulbs E27", "maintenance", "pcs", 34, 12)]])
    print(f"Demo data ready: {len(out['reservations'])} reservations, {len(exp)} expenses, {len(emps)} employees.")
    print("Accounts are listed in README.md. Remove demo data before going live: manage.py purge-demo")

def purge():
    """Remove demo bookings, money, staff and accounts. The catalogue, content and settings stay."""
    if not db.val("select count(*) from users where role = 'admin' and email not like '%@nuvora.example' and status = 'active'"):
        sys.exit("Create your own administrator first (manage.py create-admin), otherwise nobody could sign in.")
    for sql in ("delete from payments where is_demo", "delete from audit_logs where entity_id in (select id::text from reservations where is_demo)", "delete from notifications where link in (select '/staff/reservations/' || id from reservations where is_demo)",
                "delete from reservations r where is_demo and not exists(select 1 from payments p where p.reservation_id = r.id)", "delete from expenses where is_demo", "delete from employees where email like '%@nuvora.example'",
                "delete from users where email like '%@nuvora.example'", "delete from clients c where email like '%@nuvora.example' and not exists(select 1 from reservations r where r.client_id = c.id)", "update settings set value = 'false' where key = 'demo_mode'"):
        print(db.run(sql), "rows:", sql.split(" where")[0])
