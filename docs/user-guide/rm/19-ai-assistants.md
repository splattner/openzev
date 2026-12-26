# Assistents d'intelligenza artifiziala (MCP)

Dumandai in assistent d'IA via [Model Context Protocol](https://modelcontextprotocol.io) (MCP)
sche tut è pront per la facturaziun, tge ch'è sa midà tar ils quints u tge sbagls ch'igl ha dà
durant l'import. openZEV sustegna dumondas cun access mo per leger da clients sco Claude Code,
Claude Desktop, Codex, Cursor ed n8n. Ils utensils resguardan Vossas autorisaziuns en las
cuminanzas ed openZEV protocollescha mintga appel d'in utensil en il log d'audit.

## Infurmaziun davart la protecziun da datas

Voss assistent po trametter nums da participants, consum, imports da quints e la cronologia dal log d'audit al
purschider da ses model, eventualmain a l'exteriur. Controllai nua ch'il purschider elavura datas e
sche Vossa cuminanza è d'accord cun quai, avant che Vus activais MCP u dais vinavant ina clav.

## Activar la funcziun

Sco standard è la funcziun deactivada. In administratur da la plattafurma sto l'emprim activar la funcziun.

1. Avri **Plattafurma → Configuraziun → Funcziuns**.
2. Activai `mcp_server_enabled`.

Uschè ditg che la funcziun è deactivada respunda il punct final MCP a tut las dumondas cun
`404`, independentamain dal fatg che Vus sajas annunziads u betg.

## Crear clavs per l'assistent

1. Avri **Conto → Tokens e clavs → Nova clav API**.
2. Dai a la clav in num expressiv sco `claude-code-mcp` ed ina data da scadenza.
3. Activai **Clav cun access mo per leger**. Cun quai funcziunan tut ils utensils da MCP, entant che
   la clav è restrenschida en l'ulteriura API.
4. Tscherni **Crear la clav** e copiai la valur. openZEV mussa la clav mo ina giada.

Mo admins e contos che administreschan u consulteschan ina cuminanza pon duvrar il punct final MCP.
La clav d'in conto cun mo la rolla da participant vegn refusada cun `403`.

## Colliar il client

Il punct final è `https://<your-openzev-host>/api/v1/mcp/` e dovra il transport MCP *Streamable
HTTP*. Tramettai la clav sco token Bearer.

### Claude Code

```bash
claude mcp add --transport http openzev \
  https://your-openzev.example.com/api/v1/mcp/ \
  --header "Authorization: Bearer ozv_3f9a1c04b7e2_kR8vN2pQ..."
```

### Configuraziun generala dal client MCP

Ils blers clients da desktop (Claude Desktop via ina punt locala HTTP-a-stdio, Cursor e.u.v.) spetgan
in bloc JSON cun il num dal server:

```json
{
  "mcpServers": {
    "openzev": {
      "url": "https://your-openzev.example.com/api/v1/mcp/",
      "headers": {
        "Authorization": "Bearer ozv_3f9a1c04b7e2_kR8vN2pQ..."
      }
    }
  }
}
```

### n8n

Agiuntai in node **MCP Client**, mettai **Endpoint** (punct final) sin
`https://your-openzev.example.com/api/v1/mcp/` e **Authentication** (autentificaziun)
sin datas d'access en il champ da chau HTTP:
`Authorization: Bearer ozv_3f9a1c04b7e2_kR8vN2pQ...`.

## Tge che Vus pudais dumandar

Tschentai Vossa dumonda en la lingua da mintgadi. L'assistent po duvrar quests utensils:

| Utensil | Tge che l'utensil mussa |
| --- | --- |
| `list_zevs` | Tge ZEV poss jau vesair? (l'emprim clamar si per survegnir l'ID d'in ZEV) |
| `list_participants` | Tgi fa dapi cura part da quest ZEV e tge puncts da mesiraziun èn attribuids? (mo nums e datas — nagina adressa dad e-mail, numer da telefon, adressa u IBAN) |
| `period_readiness` | Sa laschan ils quints per questa perioda da facturaziun generar e tge impedischa quai? |
| `find_invoices` | Tge quints van a prà cun questa persuna, perioda u status? |
| `explain_invoice` | Sparter in quint en sias posiziuns ed al cumparegliar cun il quint precedent da la medema persuna |
| `import_triage` | Tge è capità tar ils ultims imports da datas da mesiraziun, e tge è ì fallà? |
| `consumption_summary` | Consum, producziun ed agen consum sur in spazi da temp, tenor mais, di u ura (ura per maximalmain in'emna); per l'entir ZEV er il consum da mintga participant e quant da quel che derivava dal ZEV |
| `consumption_profile` | Il di en media d'ina persuna: quant ch'ella dovra en mintg'ura e quant che deriva da l'electricitad solara dal ZEV |
| `data_gaps` | Tar tge puncts da mesiraziun mancan valurs mesiradas, e nua? |
| `live_energy` | Tge ch'il ZEV producescha e dovra gist, quant ch'i vanza, tge puncts da mesiraziun che furneschan valurs e cura che la producziun è probablamain la pli auta (mo cun datas d'energia live messas en funcziun; valurs directivas, mai per la facturaziun) |
| `audit_query` | Tgi ha fatg cura tge? |

Dumandai per exempel «È il ZEV Sonnenhof pront per la facturaziun dal segund quartal?»,
«Pertge è il quint OZV-00013 pli aut che quel dal quartal precedent?» u «Tge quintaders han
largias durant ils ultims 30 dis?»

## Cunfins

- **Mo leger.** L'assistent na po betg midar datas e betg approvar u trametter quints.
- **Consum aggregà.** Ils utensils resumeschan valurs mesiradas tenor mais, di u ura. Valurs per
  ura datti per il pli bler in'emna. Las singulas valurs mesiradas da 15 minutas n'èn betg
  disponiblas.
- **Clav API necessaria.** Il client sto sustegnair ina clav API en il header `Authorization`
  (`Bearer` u `Api-Key`). Clients che sustegnan mo OAuth na pon betg sa colliar.
- **Glistas da resultats limitadas.** Sch'ina glista è scursanida, limitai il spazi da temp u numnai
  ina persuna specifica.

## Revocar l'access

Tscherni **Conto → Tokens e clavs → Revocar**. L'assistent perda l'access tar la proxima dumonda.
[Era in admin po revocar la clav](16-api-keys.md#in-administratur-po-revocar-vossa-clav).

## Senda d'audit

openZEV protocollescha l'utensil, ils arguments, il prefix da la clav e, sche enconuschent, la
cuminanza. Tschertgai en il log d'audit da la plattafurma **Dumonda da l'assistent da IA** cun la
funtauna **Assistent d'intelligenza artifiziala**. Admins pon filtrar tenor `mcp.tool.call` sut
**Filters tecnics**. Vus pudais era dumandar l'assistent da controllar il log cun `audit_query`.

## Schliar problems

| Sintom | Motiv |
| --- | --- |
| `404` al punct final | Dumandai in administratur da controllar `mcp_server_enabled`. |
| `401` | La clav manca, è faussa, revocada u scadida. Ils motivs èn ils medems sco tar mintga clav API — vesair [Clavs API → Schliar problems](16-api-keys.md#schliar-problems). |
| `403` | Il conto associà a la clav n'ha ni dretgs d'administraziun ni dretgs d'invista en ina cuminanza (per exempel sch'el ha mo la rolla da participant) u l'access è vegnì retratg. Mo ils administraturs da la plattafurma e las persunas cun la rolla Administraziun u Invista pon duvrar MCP. |
| L'assistent annunzia `Permission denied` u `not found` | Controllai l'ID da la cuminanza u dal quint e Voss access a questa cuminanza. |
| Las respostas paran antiquadas | Dumandai l'assistent da clamar danovamain l'utensil. Las dumondas MCP legian adina las datas actualas senza in agen arcun intermediar. |
