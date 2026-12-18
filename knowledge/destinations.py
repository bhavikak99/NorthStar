"""Arrival basics per country for international students. Rules of thumb; check official sites."""

DEST = {
    "Germany": {
        "currency": "EUR (€)", "lang": "German",
        "tipping": "Round up or add 5–10% at restaurants; say the total you want to pay when you hand over money.",
        "emergency": "112 (police 110)", "power": "Type C/F plugs, 230V",
        "sim": "Prepaid SIMs need ID checks by law (passport video-ident). Aldi Talk, Lebara or Telekom prepaid work well.",
        "immigration": "Have your visa, admission letter, blocked account / proof of funds and health insurance ready.",
        "first_week": ["Register your address (Anmeldung) at the Bürgeramt within 14 days; book the appointment early.",
                       "Open a bank account and activate your blocked account payouts.",
                       "Get the Deutschlandticket for unlimited local and regional public transport.",
                       "Shops are closed on Sundays; buy groceries on Saturday."],
        "culture": ["Punctuality matters: on time means a few minutes early.",
                    "Bottles have a deposit (Pfand); return them at the supermarket machine.",
                    "Carry some cash: smaller places may not take cards."],
        "phrases": {"Hello": "Hallo", "Thank you": "Danke", "Excuse me": "Entschuldigung",
                    "Do you speak English?": "Sprechen Sie Englisch?", "Where is the train station?": "Wo ist der Bahnhof?"},
    },
    "United States": {
        "currency": "USD ($)", "lang": "English",
        "tipping": "18–20% at sit-down restaurants, $1–2 per drink at bars, 15–20% for taxis and rideshares.",
        "emergency": "911", "power": "Type A/B plugs, 120V",
        "sim": "Prepaid or eSIM from T-Mobile, AT&T, Verizon or Mint Mobile; no SSN needed.",
        "immigration": "Carry your passport, F-1/J-1 visa, signed I-20/DS-2019, admission letter and proof of funds in your hand luggage. You can't enter more than 30 days before your program start date.",
        "first_week": ["Check in with your international student office so your SEVIS record is activated.",
                       "Open a bank account; apply for an SSN only if you get an on-campus job.",
                       "Prices don't include sales tax: it's added at the register."],
        "culture": ["\"How are you?\" is a greeting; \"Good, thanks, you?\" is the answer.",
                    "Personal space and queues are respected.",
                    "Professors are often called by first name, but ask first."],
        "phrases": {},
    },
    "United Kingdom": {
        "currency": "GBP (£)", "lang": "English",
        "tipping": "10–12.5% at restaurants, but check the bill: a service charge is often already added.",
        "emergency": "999 or 112", "power": "Type G plugs, 230V",
        "sim": "Prepaid SIMs from EE, Vodafone, Three or giffgaff; no ID needed.",
        "immigration": "Your Student visa is an eVisa: sign in to your UKVI account and have your CAS and passport details ready.",
        "first_week": ["Register with a GP (local doctor) near your accommodation.",
                       "Use contactless cards on buses and the Tube; no need for cash.",
                       "Get a 16–25 Railcard for a third off train fares."],
        "culture": ["Queue patiently; cutting in is a big deal.", "\"Cheers\" can mean thanks.",
                    "Weather small talk is a genuine social skill."],
        "phrases": {},
    },
    "Canada": {
        "currency": "CAD ($)", "lang": "English/French",
        "tipping": "15–20% at restaurants and for taxis.", "emergency": "911", "power": "Type A/B plugs, 120V",
        "sim": "Prepaid plans from Fido, Koodo, Public Mobile or Freedom.",
        "immigration": "Your study permit is issued at the airport: bring the port-of-entry letter, acceptance letter, proof of funds/GIC and passport.",
        "first_week": ["Apply for a SIN at Service Canada if you plan to work.",
                       "Sign up for provincial health coverage or your school's plan.",
                       "Buy a proper winter coat and boots before it gets cold."],
        "culture": ["People apologise a lot; it's politeness.", "Hold doors for the person behind you."],
        "phrases": {"Hello": "Bonjour (Québec)", "Thank you": "Merci"},
    },
    "Australia": {
        "currency": "AUD ($)", "lang": "English",
        "tipping": "Not expected; 10% for great service is a nice extra.", "emergency": "000",
        "power": "Type I plugs, 230V",
        "sim": "Prepaid SIMs from Telstra, Optus or Vodafone at the airport or supermarkets.",
        "immigration": "Biosecurity is strict: declare all food, plants and medicines on your card or face big fines.",
        "first_week": ["Get a Tax File Number (TFN) if you'll work.", "Make sure your OSHC health cover is active.",
                       "Get the local transport card (Opal in Sydney, myki in Melbourne)."],
        "culture": ["\"No worries\" means you're welcome / it's fine.", "Wear sunscreen: the UV index is very high."],
        "phrases": {},
    },
    "Ireland": {
        "currency": "EUR (€)", "lang": "English",
        "tipping": "About 10% at restaurants if service isn't included.", "emergency": "112 or 999",
        "power": "Type G plugs, 230V", "sim": "Prepaid SIMs from Three, Vodafone or Eir.",
        "immigration": "Non-EEA students register with Immigration Service Delivery for an IRP card after arrival; book early.",
        "first_week": ["Get a Leap Card for buses, Luas and DART.", "Apply for a PPS number if you'll work."],
        "culture": ["\"What's the craic?\" means how's it going.", "Rain jacket > umbrella."],
        "phrases": {},
    },
    "France": {
        "currency": "EUR (€)", "lang": "French",
        "tipping": "Service is included; round up or leave a few euros for good service.",
        "emergency": "112 (medical 15, police 17)", "power": "Type C/E plugs, 230V",
        "sim": "Prepaid SIMs from Free, Orange, SFR or Bouygues.",
        "immigration": "If you have a VLS-TS student visa, validate it online within 3 months of arriving.",
        "first_week": ["Register for French social security (étudiant-etranger.ameli.fr).",
                       "Apply for CAF housing aid once you have a lease.", "Get a Navigo pass in Paris."],
        "culture": ["Always say \"Bonjour\" when you enter a shop.", "Lunch breaks are long and taken seriously."],
        "phrases": {"Hello": "Bonjour", "Thank you": "Merci", "Excuse me": "Excusez-moi",
                    "Do you speak English?": "Parlez-vous anglais ?", "Where is the metro?": "Où est le métro ?"},
    },
    "Netherlands": {
        "currency": "EUR (€)", "lang": "Dutch",
        "tipping": "Optional; round up or 5–10% for good service.", "emergency": "112",
        "power": "Type C/F plugs, 230V", "sim": "Prepaid SIMs from Lebara, Lyca, KPN or Vodafone.",
        "immigration": "Collect your residence permit from the IND and register at your municipality to get a BSN.",
        "first_week": ["Get an OV-chipkaart or use contactless on trains and trams.", "Buy a second-hand bike."],
        "culture": ["Never walk in bike lanes.", "Some shops only take debit cards, not credit cards.",
                    "People are direct; it isn't rudeness."],
        "phrases": {"Hello": "Hallo", "Thank you": "Dank je wel", "Excuse me": "Pardon",
                    "Do you speak English?": "Spreekt u Engels?"},
    },
    "Japan": {
        "currency": "JPY (¥)", "lang": "Japanese",
        "tipping": "Don't tip; it can cause confusion.", "emergency": "110 police, 119 fire/ambulance",
        "power": "Type A plugs, 100V", "sim": "eSIMs or prepaid data SIMs at the airport; Suica/PASMO for transport.",
        "immigration": "At major airports you get your residence card on arrival; register your address at the ward office within 14 days.",
        "first_week": ["Join National Health Insurance at the ward office.", "Carry cash: many small places are cash only."],
        "culture": ["Be quiet on trains and don't take phone calls.", "Take your shoes off at home entrances."],
        "phrases": {"Hello": "Konnichiwa", "Thank you": "Arigatou gozaimasu", "Excuse me": "Sumimasen",
                    "Do you speak English?": "Eigo o hanasemasu ka?"},
    },
    "India": {
        "currency": "INR (₹)", "lang": "Hindi/English",
        "tipping": "About 10% at restaurants if service isn't included.", "emergency": "112",
        "power": "Type C/D/M plugs, 230V",
        "sim": "Foreigners need passport, visa and a photo for a SIM; buy from an official Airtel or Jio store.",
        "immigration": "If you're staying 180+ days, register on the e-FRRO portal within 14 days of arriving.",
        "first_week": ["Carry some cash; digital payment apps may need an Indian bank account.",
                       "Use prepaid taxis or app cabs from the airport."],
        "culture": ["Bargaining is normal in markets, not in malls.", "Dress modestly for temples."],
        "phrases": {"Hello": "Namaste", "Thank you": "Dhanyavaad", "How much?": "Kitna hai?"},
    },
}

NATIONALITY = {"indian": "India", "chinese": "China", "nigerian": "Nigeria", "kenyan": "Kenya",
               "vietnamese": "Vietnam", "nepali": "Nepal", "pakistani": "Pakistan", "bangladeshi": "Bangladesh",
               "brazilian": "Brazil", "mexican": "Mexico", "korean": "South Korea", "american": "United States"}


def brief(country: str, city: str | None = None) -> str | None:
    d = DEST.get(country)
    if not d:
        return None
    where = f"{city}, {country}" if city and city != country else country
    lines = [f"**Arriving in {where}**",
             f"• Money: {d['currency']}. Tipping: {d['tipping']}",
             f"• Emergency: {d['emergency']}. Power: {d['power']} (bring an adapter).",
             f"• SIM: {d['sim']}",
             f"• At immigration: {d['immigration']}",
             "**First week**"] + [f"• {x}" for x in d["first_week"]] + ["**Culture notes**"] + [f"• {x}" for x in d["culture"]]
    if d["phrases"]:
        lines.append(f"**Handy {d['lang']} phrases**")
        lines += [f"• {en}: {loc}" for en, loc in d["phrases"].items()]
    return "\n".join(lines)
