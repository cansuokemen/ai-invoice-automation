# ai-invoice-automation

[English](README.md) · **Türkçe**

PDF faturaları okur, alanları çıkarır ve tutmayanları işaretler. Böylece her faturayı tabloya elle geçirmek yerine yalnızca sorunlu faturalara bakmak yeterli olur.

![Web uygulaması: üç örnek fatura okunuyor, ikisi nedeniyle birlikte işaretleniyor, eksik fatura numarası girilince fatura yeniden kontrol edilip onaylanıyor](docs/web-app.gif)

<sub>Çalışan uygulamanın ekran görüntüleri; okuma aşaması görünsün diye bekleme uzatıldı.</sub>

**Kısaca**

- **Kullanım:** PDF'ler bir web sayfasına sürüklenip bırakılır (telefonda da çalışır). Firma, vergi numarası, fatura numarası, tarih, para birimi ve tutarları Claude okur.
- **Kontroller:** eksik bir alan varsa ya da ara toplam + KDV ≠ toplam ise fatura nedeniyle birlikte "Needs review" (inceleme gerekiyor) olarak işaretlenir. Alanlar yerinde düzeltilir ve yeniden kontrol edilir; sonuçların hepsi CSV olarak indirilebilir.
- **Ölçüm:** 10 faturalık test setinde 80 / 80 alan ve 10 / 10 fatura doğru ([ayrıntılar](#değerlendirme)).
- **Gözetimsiz mod:** aynı motor n8n içinde çalışır; bir gelen kutusu klasörüne bırakılan PDF'leri `approved/` ve `review/` klasörlerine ayırır.
- **Kullanılanlar:** Python, FastAPI, Pydantic, Claude API, n8n, Docker, sade HTML/JS, pytest.

## Web uygulaması

`docker compose up` sonrasında http://localhost:8000 adresini aç ([Çalıştırma](#çalıştırma)). PDF'leri bırak (telefonda dokunup seç); her biri okunur, kontrol edilir ve bir kart olarak gösterilir. İşaretli faturalar nedenini yazar ve alanları yerinde düzeltilebilir: kaydedince alanlar `POST /validate` ile aynı kurallardan yeniden geçer. **Accept as is** uyarıya rağmen onaylar, **Download CSV** her şeyi durumuyla ve bir kişinin değiştirip değiştirmediğiyle birlikte dışa aktarır. **Try three sample invoices** hızlı bir deneme için sahte faturaları yükler.

<img src="docs/web-app-phone.png" width="400" alt="Web uygulaması bir Android telefonda: ara toplam ile KDV'nin toplamı tutmadığı için işaretlenmiş bir fatura">

<sub>Android emülatörü, Chrome. Sonuçlar tarayıcıda kalır (localStorage); PDF'ler hiçbir yerde saklanmaz.</sub>

## Gözetimsiz mod (n8n)

Bir n8n iş akışı gelen kutusu klasörünü izler ve aynı okuyucuyu HTTP servisi olarak çağırır; her fatura `approved/` ya da `review/` içine JSON olarak düşer.

![Gelen kutusuna iki fatura bırakılıyor; n8n tutarlı olanı approved/, toplamı tutmayanı review/ klasörüne gönderiyor](docs/demo.gif)

<sub>Çalışan akıştan `scripts/make_demo_gif.py` ile kaydedildi; her satır gerçek çıktı, yalnızca bekleme kısaltıldı.</sub>

## Mimari

```mermaid
flowchart TB
    inbox[/"files/inbox/*.pdf"/]
    subgraph compose ["docker compose"]
        trigger["n8n: klasör tetikleyici, dosyayı oku"]
        api["okuyucu (FastAPI)<br/>yalnızca PDF, en fazla 10 MB"]
        rules["kurallar: zorunlu alanlar,<br/>ara toplam + KDV = toplam"]
        route{"n8n: inceleme gerekli mi?"}
    end
    claude[("Claude API")]

    inbox --> trigger
    trigger -->|"POST /extract"| api
    api -->|"PDF belge olarak"| claude
    claude -->|"şemaya ayrıştırılmış alanlar"| rules
    rules -->|"JSON + needs_review"| route
    route -->|hayır| approved[/"files/approved/*.json"/]
    route -->|evet| review[/"files/review/*.json"/]
```

## Ne yapıyor

- **Okuma:** PDF Claude'a belge olarak gider; yanıt bir Pydantic şemasına ayrıştırılır (firma, vergi no, fatura no, tarih, para birimi, ara toplam, KDV, toplam). Türkçe ve İngilizce düzenler, `10.000,00 TL` biçimindeki tutarlar ve `03.12.2026` biçimindeki tarihler ek ayrıştırma kodu olmadan okunur.
- **Doğrulama:** zorunlu bir alan eksikse ya da `ara toplam + KDV != toplam` ise fatura incelemeye ayrılır. Modelden tahmin etmek yerine boş (null) döndürmesi istenir.
- **Web uygulaması:** aynı FastAPI uygulamasının sunduğu sade HTML/CSS/JS; derleme adımı yok. Yüklemeler ikişer ikişer işlenir; CSV'deki metin hücreleri tablo programlarında formül olarak çalışmaya karşı korunur.
- **Servis:** `POST /extract` PDF olmayan dosyaları (415) ve 10 MB'tan büyükleri (413) reddeder; API hatasında sahte sonuç yerine 502 döner.
- **İş akışı:** n8n klasör tetikleyici → okuyucu → IF → `approved/` ya da `review/` içinde JSON dosyası.

## Değerlendirme

`samples/` 10 sahte fatura içerir (Türkçe ve İngilizce; TRY, EUR, USD, GBP; %0–25 KDV; ikisinin toplamı yanlış, birinin fatura numarası yok). `samples/expected.json` içindeki beklenen değerler PDF'leri çizen veriden gelir.

| Ölçüt | Sonuç |
|---|---|
| Alan doğruluğu | 80 / 80 (%100) |
| Tamamen doğru belge | 10 / 10 |
| İnceleme işareti doğru | 10 / 10 |

Bunlar temiz, makineyle üretilmiş PDF'ler; set modelin sınırlarından çok akışı ve doğrulama mantığını ölçer. Taranmış ya da dağınık gerçek faturalar bir sonraki, daha zor test olur.

## Çalıştırma

Python 3.12+, Docker ve bir Anthropic API anahtarı gerekir.

```bash
cp .env.example .env               # anahtarını .env içine yaz (git bu dosyayı yok sayar)
```

**Tüm akış (n8n + okuyucu):**

```bash
docker compose up -d --build            # web uygulaması: http://localhost:8000
docker compose exec n8n n8n import:workflow --input=/workflows/invoice-pipeline.json
docker compose exec n8n n8n publish:workflow --id=invoicePipeline01
docker compose restart n8n
cp samples/invoice-01.pdf files/inbox/   # sonuç birkaç saniye içinde files/approved/ içinde
```

n8n editörü http://localhost:5678 adresinde (yalnızca bu bilgisayara açık). n8n klasör tetikleyiciyi varsayılan olarak kapatır; `docker-compose.yml` yalnızca o düğümü açar ve n8n'in dosya erişimini `files/` ile sınırlar.

**Docker olmadan okuyucu ve değerlendirme:**

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
set -a; . ./.env; set +a
.venv/bin/python scripts/make_samples.py          # örnekleri ve expected.json'u yeniden üret
.venv/bin/python src/extract.py samples/*.pdf -o output/invoices.csv
.venv/bin/python src/eval.py output/invoices.csv samples/expected.json
.venv/bin/uvicorn service:app --app-dir src --port 8000   # yalnızca web uygulaması
```

**Testler** (çevrimdışı, Claude çağrısı taklit edilir):

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

## Dosya düzeni

```
src/extract.py        okuma + doğrulama, CSV yazan komut satırı aracı
src/service.py        FastAPI: web uygulaması, /extract, /validate
src/web/              web uygulaması (index.html, app.js, app.css)
src/eval.py           bir CSV'yi expected.json ile karşılaştırır
scripts/make_samples.py  sahte faturalar + doğru cevaplar
scripts/make_demo_gif.py çalışan akışı docs/demo.gif olarak kaydeder (requirements-dev.txt gerekir)
tests/                servis testleri (pytest)
n8n/invoice-pipeline.json  iş akışı
docker-compose.yml    okuyucu + n8n
```

## Sıradakiler

- [ ] Klasör tetikleyicinin yanına e-posta tetikleyici (IMAP)
- [ ] Onaylanan faturaları JSON dosyası yerine bir tabloya yazmak
- [ ] Daha zor değerlendirme seti: taranmış ve gerçek düzenler
