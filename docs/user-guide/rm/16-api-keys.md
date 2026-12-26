# Clavs API

Utilisai ina clav API per acceder ad openZEV or d'in script senza memorisar Voss pled-clav u renovar
in token da sesida. Mintga clav ha in agen num en il log d'audit e sa lascha revocar
independentamain.

![Tab Clavs API en il conto](../screenshots/16c-account-api-keys.png)

!!! note "Tokens e clavs"
    **Conto → Tokens e clavs** enumerescha clavs API, [tokens per ils pretschs
    da l'electricitad](23-price-feed.md), [Tokens
    d'analisa](21-analytics-and-grafana.md#tokens-danalisa) e [Tokens da datas
    d'energia](20-energy-data.md#trametter-sez-datas-push-u-datoteca). Controllai qua ils dretgs,
    l'ultim diever e la scadenza u revocai las datas d'access. Tscherni in tip per filtrar. **Tuts**
    u **Reinizialisar ils filters** restabilescha la glista.

## Crear clavs

1. Avri **Conto → Tokens e clavs**.
2. Tscherni **Nova clav API**.
3. Numnai il script u l'incumbensa, p.ex. `nightly consumption export`.
4. Tscherni ina data da scadenza. Il termin da standard è d'in onn.
5. Activai **Clav cun access mo per leger**, sch'il script legia mo (vesair sutvart).
6. Tscherni **Crear la clav**.

La clav vegn mussada **ina giada**:

```text
ozv_3f9a1c04b7e2_kR8vN2pQ...
```

Copiai immediatamain la clav. openZEV memorisescha mo ina valur hash e na po betg mussar la clav
danovamain. Sche Vus la perdais, revocai ella e creai ina nova.

## Duvrar clavs

Tramettai la clav en il champ da chau HTTP `Authorization` cun il schema `Api-Key`:

```bash
curl -H "Authorization: Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..." \
     https://your-openzev.example.com/api/v1/zev/zevs/
```

In exempel cumplet cun ils ZEV visibels per Vus ed ils quints d'in da quels:

```bash
#!/usr/bin/env bash
set -euo pipefail

OPENZEV_URL="https://your-openzev.example.com"
OPENZEV_KEY="ozv_3f9a1c04b7e2_kR8vN2pQ..."

api() {
  curl -sS -H "Authorization: Api-Key ${OPENZEV_KEY}" "${OPENZEV_URL}/api/v1/$1"
}

# Tge ZEV èn visibels cun questa clav?
api "zev/zevs/" | jq -r '.results[] | "\(.id)  \(.name)"'

# Quints d'in sulet ZEV
ZEV_ID=$(api "zev/zevs/" | jq -r '.results[0].id')
api "invoices/invoices/" \
  | jq -r --arg zev "$ZEV_ID" \
      '.results[] | select(.zev == $zev) | "\(.invoice_number)  \(.status)  CHF \(.total_chf)"'
```

En quest exempel filtrescha `jq` ils resultats. Ils puncts finals per glistas furneschan tut las
datas che Voss conto dastga vesair ed **ignoreschan parameters da dumonda nunenconuschents**.
Perquai para `?zev_id=...` da funcziunar, era sch'ils resultats n'èn betg filtrads. Filtrai ils
resultats en il client u limitai il dumber da paginas che Vus clamais giu.

Mintga pagina cuntegna fin a 50 inscripziuns (`count`, `next`, `previous`, `results`). Suandai
`next` per leger l'ulteriur cuntegn.

Er in assistent d'IA po leger Vossas datas dad openZEV cun ina clav API. Vesair
[Assistents d'intelligenza artifiziala (MCP)](19-ai-assistants.md) per far dumondas davart in
ZEV a Claude, Cursor u n8n.

Per diagrams descriva [Datas d'analisa e Grafana](21-analytics-and-grafana.md) il punct final
d'analisa cun access da lectura ed ils tokens d'analisa cun dretgs limitads. Quels èn pli
adattads per ina survista grafica ch'ina clav cun access cumplain al conto.

## Chattar puncts finals

Il schema OpenAPI sut `/api/schema/` sin Vossa installaziun enumerescha ils puncts finals cun lur
champs da dumonda e da resposta. El vegn generà or dal code e lascha davent intgins filters e corps
da resposta. Per leger na dovri nagina clav. Telechargiai il schema sco JSON. Senza `?format=json` survegnis Vus YAML.

```bash
curl -fsS -o openzev-schema.json \
     "https://your-openzev.example.com/api/schema/?format=json"

# Enumerar tut ils puncts finals
jq -r '.paths | to_entries[] | .key as $path | .value | keys[]
       | ascii_upcase + " " + $path' openzev-schema.json
```

Per examinar ils champs ed empruvar las dumondas, importai la datoteca sin Voss computer en in client
API che legia OpenAPI 3.0. Mettai l'URL da basa dal client sin Vossa installaziun, p.ex.
`https://your-openzev.example.com`: la datoteca na numna nagin server, e sias vias d'access cuntegnan gia
`/api/v1/`. N'insertai betg ina clav en ina pagina d'internet per mussar schemas u en Swagger UI,
sche Voss operatur l'ha activà: scripts da terzs pudessan duvrar ella là.

## Tge ch'ina clav dastga e tge betg

Ina clav **ha ils medems dretgs sco Vus**. La clav d'in participant vesa mo sias datas, la clav d'ina
administraziun vesa ils ZEV, als quals ella ha access. Ina clav na conceda mai dretgs che Vus na
possedais betg gia.

### Clav cun access mo per leger

L'API REST refusa `POST`, `PUT`, `PATCH` e `DELETE` cun ina clav cun access mo per leger
(`403 This API key is read-only.`). Il [punct final dal MCP](19-ai-assistants.md) accepta `POST`
cun ina clav cun access mo per leger, perquai che tut ses utensils legian be datas.

Ina clav cun access mo per leger po palesar nums, adressas, adressas dad e-mail e profils da
consum dals participants en il champ d'applicaziun da Voss conto. Protegi ella gist uschè bain
sco in export da questas datas.

### Puncts finals bloccads per clavs

Intgins puncts finals refusan l'autentificaziun da la clav independentamain da Vossa rolla e furneschan
`403` cun `This endpoint cannot be used with an API key. Sign in instead.`:

| Punct final | Pertge |
| --- | --- |
| `auth/token/refresh/` | I na dastga betg esser pussaivel da transfurmar ina clav en ina sesida dal navigatur. |
| `auth/me/change-password/`, `auth/me/set-initial-password/`, `auth/me/reset-password/` | Uschiglio pudess ina clav vegnida en ils fauss mauns serrar ora la persuna reala |
| `auth/me/` (PATCH), `auth/me/email-change/` | Sche l'adressa dad e-mail dal conto sa mida, vegnan er ils links per redefinir il pled-clav tramess a la nova adressa. |
| `auth/me/sessions/revoke/`, `auth/users/<id>/revoke-sessions/` | Ina clav na dastga betg pudair terminar las sesidas da ses titular |
| `auth/users/` (access da scriver), `auth/users/<id>/impersonate/` | Ina clav d'admin na dastga betg sa dar ora sco insatgi auter |
| `auth/me/api-keys/` | Ina clav che po far novas clavs fa la revocaziun senza senn |

La regla davos la glista: ina clav na dastga betg tutgar datas d'access u sesidas. Tras quai resta
ina clav vegnida en ils fauss mauns in element d'access revocabel empè d'ina surpigliada permanenta dal conto.

Nua che quai è util, resta l'access da lectura pussaivel. `GET auth/me/` funcziuna per mintga
clav. `GET auth/users/` furnescha la glista da tut ils utilisaders da questa instanza. Mo clavs
d'admin han access a questa glista. Las autras clavs vegnan refusadas.

## Limitas per il dumber da dumondas

Dumondas autentifitgadas cun clav èn limitadas sin **600 dumondas per ura e clav** (configurabel sur
`API_KEY_THROTTLE_RATE`). In surpassament furnescha HTTP 429 cun `"code": "throttled"` ed in messadi
`detail` legibel.

Questa limita generala vala per clav. Glista d'audit ed export JSON partan sco standard ina limita
separada da 60 dumondas per minuta e conto sur tut las clavs e sesidas dal navigatur
(`AUDIT_LIST_THROTTLE_RATE`). Sesidas da navigatur èn exceptadas da la limita generala da clavs;
ils puncts finals per annunzia, registraziun, refresh, conferma ed OAuth possedan atgnas limitas per IP (guardar
`AUTH_*_THROTTLE_RATE`).

Sch'il server po stimar il temp da spetga, inditgeschan il champ da chau HTTP `Retry-After` e
`params.wait_seconds` il medem dumber da secundas. Spetgai uschè ditg avant la proxima emprova.
Sche tuttas duas indicaziuns mancan, duvrai il retard usità da Voss script.

## Data da scadenza

Mintga clav mussa sia data da scadenza en la glista e vegn marcada ils ultims 14 dis sco **Scada
bainbaud**. Ina clav scadida vegn refusada sco ina revocada cun `401`.

Il termin na vegn betg prolungà automaticamain. Creai ina nova clav, adattai il script e
revocai pir lura la clav veglia. Uschia evitais Vus in'interrupziun.

## Revocar la clav

Tscherni **Revocar** sper la clav. La revocaziun ha effect a partir da la **proxima dumonda**.
I na dat nagina memoria intermediara.

Revocai ina clav en ils suandants cas:

- Il script che dovra la clav vegn mess ord funcziun.
- La clav pudess esser daventada publica, per exempel tras in commit, in ticket u in messadi en il chat.
- Ina persuna che ha access a la clav banduna l'organisaziun.

La revocaziun è definitiva. Mintga script che dovra vinavant la clav survegn immediatamain
`401`. Controllai perquai ordavant la colonna **Duvrà sco ultim**.

### In administratur po revocar Vossa clav

Sut **Plattafurma → Contos → Tokens e clavs** (`/admin/accounts/tokens`) pon admins consultar il
possessur, il prefix, il champ d'applicaziun, l'ultim diever e la scadenza da mintga clav e revocar quella. Il
log d'audit protocollescha clav ed admin. Mo Vus pudais crear ina clav per Voss conto sut **Conto →
Tokens e clavs**. Ina clav po surviver ina sesida d'annunzia e dumondas vegnan attribuidas a Voss
conto.

### Midar Voss pled-clav na revochescha betg Vossas clavs

Cun midar il pled-clav terminais Vus las autras sesidas en il navigatur. Las clavs API restan
valaivlas per ch'ina midada da rutina dal pled-clav n'interrumpia betg las automatisaziuns.
Sche Vus midais il pled-clav **perquai che Vus suspectais in access nunautorisà**, revocai er
Vossas clavs.

## Senda d'audit

Las endataziuns d'audit identifitgeschan la funtauna sco **Clavs API** e numnan il num da la clav.
L'inscripziun resta en il log er suenter la revocaziun, uschia che acziuns passadas restan chapaivlas.

## Schliar problems

| Sintom | Motiv |
| --- | --- |
| `401 Invalid or expired API key.` | Clav faussa, revocada, scadida u tagliada giu; u il conto appartegnent è vegnì deactivà. Il messadi è intenziunadamain il medem en tut ils cas. |
| `403 This API key is read-only.` | La clav permetta mo da leger e la dumonda n'è betg in `GET` / `HEAD` / `OPTIONS`. Creai ina nova clav senza questa opziun. |
| `403 This endpoint cannot be used with an API key.` | Vesair [Puncts finals bloccads per clavs](#puncts-finals-bloccads-per-clavs). |
| `429 Request was throttled.` | La limita da dumondas per ura è surpassada. Spetgai il temp inditgà en `Retry-After` u reduci la frequenza da las dumondas dal script. |
| `401` tar ina clav che funcziunava ier | Controllai la data da scadenza en la glista da clavs; ina clav scadida vegn refusada sco ina revocada. |

## Indicaziuns da segirezza

- **Tractai la clav sco in pled-clav.** Memorisai ella en ina variabla d'ambient u en in
  deposit per secrets. Na la memorisai mai en ina datoteca che Vus agiuntais ad in commit.
  Il prefix `ozv_` gida ils programs da controlla a chattar clavs publitgadas per sbagl.
- **Duvrai ina clav per mintga intent.** Vus pudais revocar mintga clav separadamain ed il
  protocol d'audit mussa tge script che ha fatg tge.
- **Limitai l'access a la lectura** sch'il script legia mo datas.
- **Defini ina data da scadenza** per che las clavs betg duvradas scadian automaticamain.
