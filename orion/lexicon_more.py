"""More offline languages for typed commands. Data only, no model.

Written from the author's general knowledge and NOT checked by native speakers.
Expect gaps. Fix or add lines freely. {o} stands for the thing you name
(a device, app or contact). Names must match your config.json keys.
Order matters inside each language: earlier lines win.
"""
import re

# each language: call, open, on, off patterns, light words, optional article regex
LANGUAGES = {
    "Spanish": dict(call=["llama a {o}", "llamar a {o}"], open=["abre {o}"], on=["enciende {o}", "prende {o}"],
                    off=["apaga {o}"], light=["luz", "lámpara"], art="(?:la |el )?"),
    "French": dict(call=["appelle {o}"], open=["ouvre {o}"], on=["allume {o}"], off=["éteins {o}", "eteins {o}"],
                   light=["lumière", "lumiere", "lampe"], art="(?:la |le |l')?"),
    "German": dict(call=["ruf {o} an", "rufe {o} an"], open=["öffne {o}", "starte {o}"],
                   on=["schalte {o} ein", "schalte {o} an", "mach {o} an", "{o} an"],
                   off=["schalte {o} aus", "mach {o} aus", "{o} aus"],
                   light=["licht", "lampe"], art="(?:das |die |den |der )?"),
    "Italian": dict(call=["chiama {o}", "telefona a {o}"], open=["apri {o}"], on=["accendi {o}"],
                    off=["spegni {o}"], light=["luce", "lampada"], art="(?:la |il |lo |l')?"),
    "Portuguese": dict(call=["liga para {o}", "ligue para {o}", "chama {o}", "telefona para {o}"],
                       open=["abre {o}", "abra {o}"], on=["liga {o}", "ligue {o}", "acende {o}", "acenda {o}"],
                       off=["desliga {o}", "desligue {o}", "apaga {o}", "apague {o}"],
                       light=["luz", "lâmpada"], art="(?:a |o |as |os )?"),
    "Dutch": dict(call=["bel {o}"], open=["open {o}"], on=["zet {o} aan", "doe {o} aan", "schakel {o} in"],
                  off=["zet {o} uit", "doe {o} uit", "schakel {o} uit"], light=["licht", "lamp"],
                  art="(?:het |de )?"),
    "Swedish": dict(call=["ring {o}", "ring upp {o}"], open=["öppna {o}"], on=["slå på {o}", "tänd {o}"],
                    off=["stäng av {o}", "släck {o}"], light=["ljuset", "ljus", "lampan", "lampa"]),
    "Greek": dict(call=["κάλεσε {o}", "τηλεφώνησε στον {o}", "τηλεφώνησε στην {o}"], open=["άνοιξε {o}"],
                  on=["άναψε {o}", "ενεργοποίησε {o}"], off=["σβήσε {o}", "απενεργοποίησε {o}"],
                  light=["φως", "το φως", "φώτα", "τα φώτα"]),
    "Romanian": dict(call=["sună {o}"], open=["deschide {o}"], on=["aprinde {o}", "pornește {o}"],
                     off=["stinge {o}", "oprește {o}"], light=["lumina", "lumină", "becul"]),
    "Russian": dict(call=["позвони {o}", "позвоните {o}"], open=["открой {o}", "запусти {o}"],
                    on=["включи {o}", "включите {o}"], off=["выключи {o}", "выключите {o}", "погаси {o}"],
                    light=["свет", "лампу", "лампа"]),
    "Ukrainian": dict(call=["зателефонуй {o}", "подзвони {o}"], open=["відкрий {o}"],
                      on=["увімкни {o}", "ввімкни {o}"], off=["вимкни {o}"], light=["світло", "лампу"]),
    "Polish": dict(call=["zadzwoń do {o}", "zadzwoń {o}"], open=["otwórz {o}"], on=["włącz {o}"],
                   off=["wyłącz {o}"], light=["światło", "światła", "lampę"]),
    "Czech": dict(call=["zavolej {o}"], open=["otevři {o}"], on=["zapni {o}", "rozsviť {o}"],
                  off=["vypni {o}", "zhasni {o}"], light=["světlo", "světla"]),
    "Turkish": dict(call=["{o} ara", "{o}'ı ara", "{o}'i ara"], open=["{o} uygulamasını aç"],
                    on=["{o} aç", "{o} yak", "{o} çalıştır"], off=["{o} kapat", "{o} söndür"],
                    light=["ışığı", "ışık", "lamba", "lambayı"]),
    "Indonesian": dict(call=["telepon {o}", "hubungi {o}", "panggil {o}"], open=["buka {o}"],
                       on=["nyalakan {o}", "hidupkan {o}"], off=["matikan {o}"], light=["lampu", "lampunya"]),
    "Vietnamese": dict(call=["gọi cho {o}", "gọi điện cho {o}", "gọi {o}"], open=["mở ứng dụng {o}", "mở app {o}"],
                       on=["bật {o}", "mở {o}"], off=["tắt {o}"], light=["đèn", "đèn phòng"]),
    "Swahili": dict(call=["piga simu {o}", "mpigie {o}"], open=["fungua {o}"], on=["washa {o}"],
                    off=["zima {o}"], light=["taa", "mwanga"]),
    "Arabic": dict(call=["اتصل بـ{o}", "اتصل ب{o}", "اتصل بـ {o}", "كلم {o}"],
                   open=["افتح {o}", "شغل تطبيق {o}"], on=["شغل {o}", "شغّل {o}", "أضئ {o}", "أشعل {o}"],
                   off=["أطفئ {o}", "اطفئ {o}"],
                   light=["الضوء", "النور", "الإضاءة", "المصباح", "اللمبة", "ضوء", "نور"]),
    "Persian": dict(call=["به {o} زنگ بزن", "با {o} تماس بگیر"], open=["{o} را باز کن", "{o} رو باز کن"],
                    on=["{o} را روشن کن", "{o} رو روشن کن"], off=["{o} را خاموش کن", "{o} رو خاموش کن"],
                    light=["چراغ", "لامپ", "نور"]),
    "Hebrew": dict(call=["התקשר ל{o}", "תתקשר ל{o}", "חייג ל{o}"], open=["פתח {o}", "תפתח {o}"],
                   on=["הדלק {o}", "תדליק {o}"], off=["כבה {o}", "תכבה {o}"],
                   light=["אור", "האור", "מנורה", "המנורה"], art="(?:את )?"),
    "Urdu": dict(call=["{o} کو فون کرو", "{o} کو کال کرو"], open=["{o} کھولو"],
                 on=["{o} چلاؤ", "{o} جلاؤ", "{o} آن کرو"], off=["{o} بند کرو", "{o} بجھاؤ"],
                 light=["بتی", "لائٹ", "روشنی"]),
    "Hindi (Devanagari)": dict(call=["{o} को फोन करो", "{o} को फ़ोन करो", "{o} को कॉल करो"], open=["{o} खोलो"],
                               on=["{o} चालू करो", "{o} जलाओ", "{o} चला दो", "{o} ऑन करो"],
                               off=["{o} बंद करो", "{o} बुझाओ", "{o} ऑफ करो"], light=["लाइट", "बत्ती", "रोशनी"]),
    "Nepali (Devanagari)": dict(call=["{o} लाई फोन गर", "{o}लाई फोन गर"], open=["{o} खोल"],
                                on=["{o} बाल", "{o} बाल्नुस्"], off=["{o} निभाउ", "{o} बन्द गर", "{o} बन्द गर्नुस्"],
                                light=["बत्ती", "लाइट"]),
    "Bengali": dict(call=["{o}কে ফোন করো", "{o} কে ফোন করো", "{o}কে কল করো"], open=["{o} খোলো"],
                    on=["{o} চালু করো", "{o} জ্বালাও", "{o} অন করো"], off=["{o} বন্ধ করো", "{o} নিভাও", "{o} অফ করো"],
                    light=["আলো", "লাইট", "বাতি"]),
    "Bengali (romanised)": dict(call=["{o} ke phone koro"], open=["{o} kholo"],
                                on=["{o} jalao", "{o} chalu koro"], off=["{o} nibhao", "{o} bondho koro"],
                                light=["alo", "batti", "light"]),
    "Thai": dict(call=["โทรหา{o}", "โทรไปหา{o}", "โทร{o}"], open=["เปิดแอป{o}"], on=["เปิด{o}"],
                 off=["ปิด{o}"], light=["ไฟ", "ไฟห้อง"]),
    "Japanese": dict(call=["{o}に電話して", "{o}に電話"], open=["{o}を開いて", "{o}を開けて"],
                     on=["{o}をつけて", "{o}つけて", "{o}をオンにして"], off=["{o}を消して", "{o}消して", "{o}をオフにして"],
                     light=["電気", "明かり", "ライト", "照明"]),
    "Korean": dict(call=["{o}에게 전화해줘", "{o}에게 전화해 줘", "{o}한테 전화해줘"], open=["{o} 열어줘", "{o} 열어"],
                   on=["{o} 켜줘", "{o} 켜 줘", "{o} 켜"], off=["{o} 꺼줘", "{o} 꺼 줘", "{o} 꺼"],
                   light=["불", "전등", "조명"]),
    "Chinese (Simplified)": dict(call=["给{o}打电话", "打电话给{o}", "呼叫{o}", "拨打{o}"],
                                 open=["打开应用{o}", "启动{o}"], on=["打开{o}", "开启{o}", "开{o}"],
                                 off=["关闭{o}", "关掉{o}", "关{o}"], light=["灯", "电灯", "灯光"]),
    "Chinese (Traditional)": dict(call=["打電話給{o}", "給{o}打電話", "撥打{o}"], open=["打開應用{o}", "啟動{o}"],
                                  on=["打開{o}", "開啟{o}", "開{o}"], off=["關閉{o}", "關掉{o}", "關{o}"],
                                  light=["燈", "電燈", "燈光"]),
}

_TEMPLATES = {"call": "call {}", "open": "open {}", "on": "turn on {}", "off": "turn off {}"}


def _compile():
    rules = []
    for name, spec in LANGUAGES.items():
        article = spec.get("art", "")
        lights = {w.strip() for w in spec["light"]}
        for kind in ("call", "open", "on", "off"):
            for pattern in spec[kind]:
                before, after = pattern.split("{o}")
                regex = re.compile(re.escape(before) + article + "(.+?)" + re.escape(after))
                rules.append((regex, kind, lights))
    return rules


_RULES = _compile()


def translate(text):
    """English command for `text` in any language above, else None."""
    text = re.sub(r"\s+", " ", text.strip().lower()).rstrip(".!?।。！？")
    for regex, kind, lights in _RULES:
        match = regex.fullmatch(text)
        if match:
            obj = match[1].strip()
            if obj in lights:
                obj = "light"
            return _TEMPLATES[kind].format(obj)
    return None
