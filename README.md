<p align="center">
  <img src="custom_components/kalavahti/brand/icon@2x.png" alt="Kalavahti" width="128">
</p>

<h1 align="center">Kalavahti</h1>

<p align="center">
🎣 Home Assistant -integraatio: kalojen rauhoitusajat ja alamitat, syönti-indeksi, viehesuositus sekä kalastusrajoitusalueet Suomen vesille.<br>
<em>Fishing rules, bite index, lure advice & restriction areas for Finland.</em>
</p>

<p align="center">
  <a href="https://github.com/PilcQ/ha-kalavahti/actions/workflows/validate.yml"><img src="https://img.shields.io/github/actions/workflow/status/PilcQ/ha-kalavahti/validate.yml?branch=main&label=Validate&logo=github" alt="Validate"></a>
  <a href="https://github.com/PilcQ/ha-kalavahti/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/PilcQ/ha-kalavahti/tests.yml?branch=main&label=Tests&logo=pytest" alt="Tests"></a>
  <a href="https://my.home-assistant.io/redirect/marketplace_repository/?owner=PilcQ&repository=ha-kalavahti&category=integration"><img src="https://img.shields.io/badge/Marketplace-Default-41BDF5.svg?logo=home-assistant" alt="Marketplace"></a>
  <a href="https://github.com/PilcQ/ha-kalavahti/releases"><img src="https://img.shields.io/github/v/release/PilcQ/ha-kalavahti?include_prereleases&label=release" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/PilcQ/ha-kalavahti" alt="License"></a>
  <a href="https://www.home-assistant.io/"><img src="https://img.shields.io/badge/Home%20Assistant-2025.3%2B-41BDF5?logo=home-assistant" alt="Home Assistant"></a>
  <a href="https://analytics.home-assistant.io/custom_integrations.json"><img src="https://img.shields.io/badge/dynamic/json?color=41BDF5&logo=home-assistant&label=installations&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.kalavahti.total" alt="Installations"></a>
  <a href="https://github.com/PilcQ/ha-kalavahti/commits/main"><img src="https://img.shields.io/github/last-commit/PilcQ/ha-kalavahti" alt="Last commit"></a>
  <a href="https://github.com/PilcQ/ha-kalavahti/issues"><img src="https://img.shields.io/github/issues/PilcQ/ha-kalavahti" alt="Issues"></a>
  <a href="https://github.com/PilcQ/ha-kalavahti/stargazers"><img src="https://img.shields.io/github/stars/PilcQ/ha-kalavahti?style=flat" alt="Stars"></a>
  <a href="https://www.buymeacoffee.com/pilcq"><img src="https://img.shields.io/badge/Buy%20me%20a%20coffee-pilcq-FFDD00?logo=buymeacoffee&logoColor=black" alt="Buy Me a Coffee"></a>
</p>

> 🌐 **Esittely kuvien kanssa:** [mitä integraatio tekee ja miten saat sen käyttöön](https://www.kulppalabs.fi/home-assistant/kalavahti/) (Kulppa Labs)

## Mitä Kalavahti tekee

Kalavahti kertoo dashboardilla jokaiselle omalle kalapaikallesi:

| Ominaisuus | Tila |
|---|---|
| 📍 Kalapaikat: koti, järvi nimellä haettuna tai mikä tahansa paikka kartalta (esim. mökki) | ✅ |
| 🃏 Oma dashboard-kortti, joka asentuu integraation mukana | ✅ |
| 🐟 Tänään rauhoitetut lajit ja alamitat | ✅ |
| 🌙 Syönti-indeksi: ilmanpaineen trendi, tuuli, veden lämpötila ja solunar | ✅ |
| 🐠 Oma syönti-indeksi kuhalle, hauelle ja ahvenelle | ✅ |
| 🎨 "Vieherasia": viehe-, perho- ja verkkosuositus järven humuksen ja näkösyvyyden mukaan | ✅ |
| 🌊 "Vesipatsas": samat suositukset syvyyskuvana, piirrettynä järven veteen | ✅ |
| 🌅 Auringonnousu ja -lasku kalapaikalla, myös kaamos ja yötön yö | ✅ |
| 🏆 "Minne tänään?" -kortti, joka vertaa kalapaikkojasi | ✅ |
| 🧊 Talvikalastus: lähin mitattu jäänpaksuus ja pilkkimiseen sopiva indeksi | ✅ |
| 🚫 Kalastusrajoitusalueet paikan kohdalla (kalastusrajoitus.fi) | ✅ |

<p align="center">
  <img src="https://raw.githubusercontent.com/PilcQ/ha-kalavahti/main/docs/images/kalavahti-card.png" alt="Kalavahti-kortti: syönti-indeksi, 48 tunnin ennuste, rauhoitukset ja alamitat" width="460">
  <br><em>Kalavahti-kortti esimerkkidatalla (järvi Pirkanmaalla, 20.5.)</em>
</p>

Säännöt ovat **valtakunnallisia vähimmäissäädöksiä**. Alueelliset rajoitukset ja osakaskuntien säännöt ovat usein tiukempia. Tarkista ne aina osoitteesta [kalastusrajoitus.fi](https://kalastusrajoitus.fi/).

## Asennus

### Home Assistant Marketplace (suositeltu)

[![Avaa Home Assistantissa](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=PilcQ&repository=ha-kalavahti&category=integration)

1. Mene **Asetukset → Marketplace** ja hae nimellä **Kalavahti**, tai avaa integraatio suoraan yllä olevasta napista.
2. Asenna **Kalavahti** ja käynnistä Home Assistant uudelleen.

**Jos haku ei löydä integraatiota**, lisää se omana repona: **Asetukset → Marketplace → ⋮ → Omat repositoriot** (*Custom repositories*), osoite `https://github.com/PilcQ/ha-kalavahti` ja tyyppi Integraatio. Asenna se sitten samalla tavalla.

### Käsin

1. Lataa `kalavahti.zip` uusimmasta [releasesta](https://github.com/PilcQ/ha-kalavahti/releases).
2. Pura se kansioon `config/custom_components/kalavahti/`.
3. Käynnistä Home Assistant uudelleen.

## Käyttöönotto

[![Lisää integraatio](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=kalavahti)

**Asetukset → Laitteet ja palvelut → Lisää integraatio → Kalavahti.** Valitse paikka jollakin kolmesta tavasta:

- **Kotisijainti:** Kalavahti ehdottaa kymmentä lähintä järveä.
- **Hae järveä:** nimellä tai kunnalla kaikista 29 584 yli hehtaarin järvestä.
- **Muu paikka kartalta:** esimerkiksi mökki. Lähimmät järvet ehdotetaan samoin.

Lopuksi valitaan vesityyppi (järvi, joki tai meri) ja se, kuuluuko paikka Vuoksen vesistöön, koska ne vaikuttavat valtakunnallisiin sääntöihin. **Veden väri** vaikuttaa viehesuositukseen. Jätä se automaattiseksi, niin Kalavahti käyttää SYKEn mittauksia, tai valitse itse, jos järveltäsi ei ole mittauksia. Lisää integraatio uudelleen jokaista uutta paikkaa varten.

Järven tai sijainnin voi vaihtaa myöhemmin integraatiomerkinnän valikosta (⋮) kohdasta **Uudelleenmääritä**. Entiteettien tunnukset säilyvät, joten automaatiot ja kojelaudat toimivat edelleen. Vesityypin, veden värin ja Vuoksen vesistön voi muuttaa myös kohdasta **Määrittele**.

## Sensorit

Jokaiselle paikalle tulee oma laite ja nämä sensorit:

| Sensori | Tila | Attribuutit |
|---|---|---|
| **Rauhoitetut lajit tänään** | lajien määrä | `species` (laji, syy, koskeeko vain rasvaevällisiä, voimassa asti, lähteen teksti), `names`, `notes` |
| **Alamitat** | lajien määrä | `sizes` (laji, cm, huomautus), `summary` esim. "Kuha 42 cm, Lohi 60 cm" |
| **Seuraava sääntömuutos** | päivämäärä | Päivä, jolloin jokin rauhoitus alkaa tai päättyy |

| **Syönti-indeksi** | 0–100 % | `mode` (`open_water` tai `ice`), `rating`, `scores` (tekijäkohtaiset pisteet), `weights` (tekijöiden painot prosentteina), `forecast` (48 h tunneittain), `solunar` (jaksot), `best_today_start`, `moon_phase`, `pressure_change_3h`, `wind_speed` |
| **Syönti-indeksi, kuha / hauki / ahven** | 0–100 % | `rating`, `scores`, `weights`, `best_today_start`, `best_today_index` |
| **Kalastuskeli** | huono / kohtalainen / hyvä / erinomainen | |
| **Paras aika tänään** | aikaleima | Tämän päivän paras kahden tunnin jakso |
| **Veden lämpötila** | °C | Lähin SYKEn mittausasema 40 km:n säteellä, ei saatavilla jääpeitteen aikana |
| **Jäänpaksuus lähimmällä asemalla** | cm | `weak_ice` (jää on liian heikkoa mitattavaksi, tila on silloin tuntematon), `clear_ice_cm` (teräsjää), `station`, `distance_km`, `measured`. Vain järvipaikoille, enintään 60 km:n päästä ja enintään 14 päivää vanha |
| **Viehesuositus** | esim. "Kuha: Jigi 10–12 cm" | `water_class` (`clear`, `brown`, `dark`, `turbid` tai tyhjä), `colour_mg_pt` (väriluku), `secchi_m` (näkösyvyys), `lake_type`, `max_depth_m`, `sunrise` ja `sunset` (auringonnousu ja -lasku kalapaikalla tänään), `sun_up_all_day` (yötön yö tai kaamos), `mode`, `methods` (pyyntitavat ja niiden suositukset), `reasons` (perustelut) |
| **Painemuutos (3 h)** | hPa | diagnostiikka |
| **Kalastusrajoitusalue** (binary) | päällä, jos paikka on rajoitusalueella, jonka kielto on voimassa tänään | `restrictions` (nimi, kiellot ja niiden kaudet, lisätieto, voimassa asti), `nearby` ja `nearby_count` (alueet 2 km:n säteellä), `last_checked` ja `check_failed` (rajapinta ei vastannut, tieto on aiemmasta hausta) |

Säännöt ja rajoitusalueiden voimassaolo lasketaan uudelleen joka yö keskiyöllä. Ne riippuvat paikan leveyspiiristä (63°30′, 64° ja 67°), vesityypistä (järvi, joki tai meri), Vuoksen vesistöstä ja Inarijärvestä.

### Miten syönti-indeksi lasketaan

Indeksi on läpinäkyvä nyrkkisääntömalli. Siinä jokainen tekijä saa pisteet 0–100, ja indeksi on niiden painotettu keskiarvo:

| Tekijä | Paino | Parhaimmillaan |
|---|---|---|
| Ilmanpaineen muutos 3 h | 35 % | hitaasti laskeva (−0,5…−3 hPa) |
| Solunar | 25 % | suuri jakso (kuu ylhäällä tai alhaalla ±1 h), lähellä uutta kuuta tai täysikuuta |
| Tuuli | 15 % | 1–6 m/s |
| Valo | 15 % | auringonnousu ja -lasku ±1,5 h |
| Veden lämpötila | 10 % | 10–18 °C |

Jos jokin tekijä puuttuu, esimerkiksi veden lämpötila jääpeitteen aikana, muiden painot skaalataan uudelleen. **Talvella** indeksi vaihtuu pilkkimiseen sopivaksi, kun lähimmällä SYKEn asemalla on mitattu jäätä:

| Tekijä | Paino | Parhaimmillaan |
|---|---|---|
| Ilmanpaineen muutos 3 h | 40 % | hitaasti laskeva |
| Solunar | 20 % | suuri jakso |
| Valo | 20 % | auringonnousu ja -lasku, päivällä lähes yhtä hyvä |
| Ilman lämpötila | 10 % | −8…+2 °C |
| Tuuli | 10 % | enintään 5 m/s |

> [!WARNING]
> Jäänpaksuus on mitattu yhdestä kohdasta, usein toiselta järveltä. Se ei kerro, kantaako jää omalla paikallasi. Mittaa jää aina itse.

**Lajikohtaiset indeksit** käyttävät samoja tekijöitä, mutta painot ja parhaat olosuhteet vaihtelevat. Myös nämä ovat nyrkkisääntöjä, eivät mitattuja saalismääriä:

| Laji | Paras valo | Paras veden lämpötila | Painottuu |
|---|---|---|---|
| Kuha | hämärä, myös yö | 15–24 °C | valo 35 % |
| Hauki | hämärä, päivällä hyvä | 8–16 °C | veden lämpötila ja tuuli 20 % |
| Ahven | päivä ja hämärä | 12–22 °C | valo 25 % |

Solunar-jaksot ja kuun vaihe lasketaan paikallisesti ilman ulkoista palvelua. Sää päivitetään 30 minuutin välein.

**Miten säännöt pysyvät ajan tasalla:** Suomenkalat.fi julkaisee säännöt tekstinä, joten Kalavahdissa on niistä rakenteinen taulukko. Kalavahti vertaa sitä rajapinnan tekstiin kahdesti päivässä. Jos lähteen teksti muuttuu, Home Assistant näyttää korjausilmoituksen, jossa kerrotaan, minkä lajien säännöt muuttuivat.

### Miten viehesuositus syntyy

| Tieto | Lähde | Mihin vaikuttaa |
|---|---|---|
| Humus (väriluku) ja näkösyvyys | SYKEn vedenlaaturekisteri, viimeisten noin 10 vuoden mediaani | Vieheen väri ja syvyys |
| Järven suurin syvyys | Järvirekisteri | Syvyys ei koskaan ylitä järven syvyyttä |
| Veden lämpötila | SYKEn mittausasema, muuten arvio vuodenajasta | Uittonopeus ja syvyys |
| Hämärä ja yö | Auringon asema | Kuhan syvyys |
| Rauhoitukset ja alamitat | Kalavahdin sääntötaulukko | Kokonaan rauhoitettu laji jää pois, alamitta näkyy kortissa |

Vesi luokitellaan väriluvun mukaan: alle 30 mg Pt/l on kirkas, 30–90 ruskehtava ja yli 90 tumma. Jos vesi on sameaa ilman humusta, se on oma luokkansa. SYKEn rekisterissä on humustyyppi tai tuore mittaus noin 4 400 järvestä. Muilla järvillä, joilla ja merellä valitse veden väri paikan asetuksista. Muuten suositus tehdään ruskehtavalle vedelle, ja kortti kertoo sen.

> [!NOTE]
> Suositukset ovat nyrkkisääntöjä, eivät mitattuja saalismääriä. Epävarmimpia ovat tarkat syvyydet ja verkkolangan väri. Kalavahti ei tiedä, mitä lajeja vedessä elää, eikä sitä, mikä pyynti on alueella sallittu. Tarkista solmuväli- ja verkkorajoitukset ennen pyyntiä.

## Ilmoitus rauhoituksen muuttuessa

Blueprint lähettää puhelimeen ilmoituksen, kun jonkin lajin rauhoitus alkaa tai päättyy kalapaikassasi, esimerkiksi "Rauhoitus päättyi: Kuha".

[![Tuo blueprint Home Assistantiin](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FPilcQ%2Fha-kalavahti%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fkalavahti%2Frauhoitus_muuttui.yaml)

Tuo blueprint, valitse **Luo automaatio**, valitse paikan **Rauhoitetut lajit tänään** -sensori ja puhelin, ja tallenna. Säännöt vaihtuvat keskiyöllä, joten ilmoitus tulee vasta valittuna kellonaikana, oletuksena klo 8. Jos Home Assistant käynnistetään uudelleen keskiyön ja sen välillä, ilmoitus jää tulematta. Blueprint: [`rauhoitus_muuttui.yaml`](blueprints/automation/kalavahti/rauhoitus_muuttui.yaml)

## Ilmoitus hyvästä kelistä

Blueprint tarkistaa ennusteen kerran päivässä ja lähettää ilmoituksen, jos seuraavan vuorokauden aikana on tarpeeksi hyvä kahden tunnin jakso, esimerkiksi "Hyvä keli huomenna klo 7.00–9.00, indeksi 78".

[![Tuo blueprint Home Assistantiin](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FPilcQ%2Fha-kalavahti%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fkalavahti%2Fhyva_keli.yaml)

Tuo blueprint, valitse **Luo automaatio**, valitse paikan **Syönti-indeksi**-sensori ja puhelin, ja tallenna. Voit muuttaa indeksin rajaa (oletus 70), tarkistuksen kellonaikaa (oletus klo 18) ja sitä, mihin aikaan alkavista keleistä ilmoitetaan (oletus klo 5–21). Blueprint: [`hyva_keli.yaml`](blueprints/automation/kalavahti/hyva_keli.yaml)

## Oma automaatio

Rauhoitusilmoitus YAML-muodossa:

```yaml
triggers:
  - trigger: state
    entity_id: sensor.mokki_rauhoitetut_lajit_tanaan
actions:
  - action: notify.mobile_app_puhelin
    data:
      message: "Rauhoitettu tänään: {{ state_attr('sensor.mokki_rauhoitetut_lajit_tanaan', 'names') }}"
```

## Dashboard-kortti

Kortti tulee integraation mukana, joten erillistä resurssia ei tarvitse lisätä. Anna sille mikä tahansa paikan Kalavahti-sensori, niin kortti löytää muut saman paikan sensorit itse.

Lisää kortti kojelaudan korttivalikosta (**Kalavahti**) ja valitse asetukset lomakkeella. Jos Home Assistant -versiosi ei näytä lomaketta, käytä YAML-muotoa:

```yaml
type: custom:kalavahti-card
entity: sensor.mokki_rauhoitetut_lajit_tanaan
# title: Mökki        # oletuksena paikan nimi
# show_sizes: false   # piilota alamitat
# show_bite: false    # piilota syönti-indeksi
# show_species: false # piilota kuhan, hauen ja ahvenen indeksit
# show_ice: false     # piilota jäänpaksuus
# show_restrictions: false  # piilota rajoitusalueet
```

Kuva kortista on [yllä](#mitä-kalavahti-tekee). Kortti näyttää syönti-indeksin mittarina, varoituksen jos paikka on rajoitusalueella, 48 tunnin ennusteen pylväinä, tulevat solunar-jaksot, päivän parhaan ajan sekä rauhoitukset ja alamitat. Napauta indeksiä, niin näet, mistä pisteet tulevat. Päivämäärät, kellonajat ja luvut näkyvät Home Assistantin käyttäjäprofiilissasi valitussa muodossa.

### Minne tänään?

Toinen kortti vertaa kaikkia lisäämiäsi kalapaikkoja ja näyttää parhaan ensimmäisenä. Se kertoo myös, jos paikka on rajoitusalueella tai lähimmällä asemalla on heikkoa jäätä. Napauta paikkaa, niin näet sen indeksin historian.

<p align="center">
  <img src="https://raw.githubusercontent.com/PilcQ/ha-kalavahti/main/docs/images/kalavahti-compare-card.png" alt="Minne tänään? -kortti: kalapaikat paremmuusjärjestyksessä" width="460">
</p>

Kortti löytyy korttivalikosta nimellä **Kalavahti: Minne tänään?**. YAML-muodossa:

```yaml
type: custom:kalavahti-compare-card
# species: kuha        # all (oletus), kuha, hauki tai ahven
# title: Minne tänään?
```

### Vieherasia

Kolmas kortti kertoo, millä kannattaa kalastaa: heittoviehe, perho, vetouistin tai verkko, ja talvikaudella myös pilkki ja jääverkko. Valitse pyyntitapa ja laji napauttamalla. Kortti näyttää välineen, koon, värin, uittotavan ja syvyyden, kaksi vaihtoehtoa sekä perustelut.

<p align="center">
  <img src="https://raw.githubusercontent.com/PilcQ/ha-kalavahti/main/docs/images/kalavahti-lure-card.png" alt="Vieherasia-kortti: jigi kuhalle tummassa humusvedessä" width="460">
  <br><em>Vieherasia: järven tiedot ovat SYKEn mittauksia, kesäilta on esimerkki</em>
</p>

Kortti löytyy korttivalikosta nimellä **Kalavahti: Vieherasia**. YAML-muodossa:

```yaml
type: custom:kalavahti-lure-card
entity: sensor.mokki_viehesuositus
# method: casting      # aluksi: casting, fly, trolling, net, ice_fishing tai ice_net
# species: kuha        # aluksi: kuha, hauki, ahven, siika, made tai kirjolohi
# show_why: false      # perustelut piilossa aluksi
# title: Vieherasia
```

### Vesipatsas

Neljäs kortti näyttää samat suositukset syvyyskuvana. Valitse laji, niin näet yhdellä silmäyksellä, millä syvyydellä heittoviehe, perho, vetouistin ja verkko pyytävät. Kuva on mittakaavassa, katkoviiva näyttää näkösyvyyden ja matalassa järvessä näkyy myös pohja. Napauta välinettä, niin näet uittotavan ja vaihtoehdot.

<p align="center">
  <img src="https://raw.githubusercontent.com/PilcQ/ha-kalavahti/main/docs/images/kalavahti-depth-card.png" alt="Vesipatsas-kortti: kuhan jigi, vaappu ja verkko syvyyden mukaan tummassa humusvedessä" width="460">
  <br><em>Vesipatsas: järven tiedot ovat SYKEn mittauksia, kesäilta on esimerkki</em>
</p>

Kortti löytyy korttivalikosta nimellä **Kalavahti: Vesipatsas**. YAML-muodossa:

```yaml
type: custom:kalavahti-depth-card
entity: sensor.mokki_viehesuositus
# species: kuha        # aluksi: kuha, hauki, ahven, siika, made tai kirjolohi
# show_why: true       # perustelut näkyvissä aluksi
# title: Vesipatsas
```

**Kumpi kortti?** Valitse Vieherasia, kun tiedät pyyntitavan ja haluat tarkat ohjeet yhdelle välineelle. Valitse Vesipatsas, kun haluat verrata välineitä ja syvyyksiä. Voit käyttää myös molempia.

## Vianetsintä

| Ongelma | Mitä tehdä |
|---|---|
| "Suomenkalat.fi ei vastaa" asennuksessa | Yritä hetken päästä uudelleen. Järvilista haetaan verkosta ensimmäisellä kerralla. |
| Syönti-indeksi ei ole saatavilla | Heti käynnistyksen jälkeen säätä vielä haetaan taustalla, mikä kestää yleensä muutaman sekunnin. Muuten säätietoja ei saatu Open-Meteosta. Tiedot haetaan uudelleen puolen tunnin välein. Rauhoitukset ja alamitat toimivat silti. |
| Veden lämpötila puuttuu | 40 km:n säteellä ei ole SYKEn mittausasemaa, tai mittaus on yli kolme päivää vanha, kuten usein jääpeitteen aikana. |
| "Rajoitusalueita ei voitu tarkistaa" | Ministeriön rajapinta ei vastaa. Kalavahti yrittää uudelleen puolen tunnin välein ja näyttää viimeksi haetun tiedon enintään 14 päivää. Tarkista paikka itse osoitteesta [kalastusrajoitus.fi](https://kalastusrajoitus.fi/). |
| Jäänpaksuus puuttuu | 60 km:n säteellä ei ole alle 14 päivää vanhaa mittausta, tai paikka on joki tai meri. Asemat mittaavat noin kymmenen päivän välein. |
| "Veden väriä ei tiedetä" | SYKEllä ei ole järvestä mittauksia, tai paikka on joki tai meri. Valitse veden väri paikan valikosta (⋮) kohdasta **Määrittele**. Uuden paikan mittausten haku kestää hetken. |
| Kortti ei näy | Päivitä selain tyhjentäen välimuisti (Ctrl+F5) tai käynnistä mobiilisovellus uudelleen. |

Virheilmoitukseen voi liittää diagnostiikan: integraatiomerkinnän valikko (⋮) → **Lataa diagnostiikka**. Koordinaatit on poistettu siitä, mutta paikan ja järven nimi näkyvät.

## Poistaminen

1. Poista Kalavahti-kortit kojelaudoilta.
2. **Asetukset → Laitteet ja palvelut → Kalavahti**: poista jokainen paikka valikosta (⋮) kohdasta **Poista**.
3. Poista integraatio Marketplacesta. Jos asensit sen käsin, poista kansio `config/custom_components/kalavahti`.
4. Käynnistä Home Assistant uudelleen.

## In English

Kalavahti shows, for each of your fishing spots in Finland, which species are protected today, the minimum sizes, a bite index (pressure trend, solunar, wind, light and water temperature) and whether a fishing restriction area applies. It also recommends lures, flies and nets based on the lake's humus content and clarity, on a detailed card or as a depth picture. Add it under **Settings → Devices & services → Add integration → Kalavahti**. The dashboard card is bundled with the integration.

## Tietolähteet

- [Suomenkalat.fi](https://suomenkalat.fi/api/): pyyntimitat, rauhoitusajat ja järvet (CC BY 4.0)
- SYKE, Järvirekisteri ja Hydrologiarajapinta: veden lämpötila ja jäänpaksuus (CC BY 4.0)
- SYKE, pintavesien tilan tietojärjestelmä (VESLA): järven humustyyppi, väriluku ja näkösyvyys (CC BY 4.0)
- Viehesuosituksen taustaa: [kalojen silmät kirkkaassa ja humusjärvessä](https://doi.org/10.1111/jfb.13759) ja [sisävesien kuha, taustaselvitys](https://www.metsa.fi/wp-content/uploads/2023/04/sisavesien_kuha.pdf) (verkon solmuväli)
- [Open-Meteo](https://open-meteo.com/): ilmanpaine ja tuuli (CC BY 4.0)
- [Kalastusrajoitus.fi](https://kalastusrajoitus.fi/), Maa- ja metsätalousministeriö: rajoitusalueet WFS-rajapinnasta (CC BY 4.0)
- Valtioneuvoston asetus kalastuksesta (1360/2015)

Data haetaan harvoin ja tallennetaan välimuistiin: järvilista kerran viikossa, säännöt ja rajoitusalueet kahdesti päivässä, vedenlaatu kerran kuussa ja sää puolen tunnin välein.

## Kehitys

```bash
pip install -r requirements_test.txt
pytest
```

## Tuki

Lisää integraatioita ja puhelinsovelluksia: [Kulppa Labs](https://www.kulppalabs.fi/home-assistant/).

Jos löydät virheen tai sinulla on idea, avaa [issue](https://github.com/PilcQ/ha-kalavahti/issues). Jos Kalavahti on sinulle hyödyllinen, voit tarjota kahvit:

<a href="https://www.buymeacoffee.com/pilcq"><img src="https://img.shields.io/badge/Buy%20me%20a%20coffee-pilcq-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=black" alt="Buy Me a Coffee"></a>

## Lisenssi

[MIT](LICENSE). Data kuuluu lähteilleen omilla lisensseillään.
