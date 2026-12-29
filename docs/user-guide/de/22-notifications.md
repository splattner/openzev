# Benachrichtigungen

Die Glocke oben rechts zeigt die Anzahl ungelesener Benachrichtigungen. Klicken Sie darauf, um die
neuesten zu sehen. Benachrichtigungen zu Rechnungen nennen keine Beträge. Benachrichtigungen zu
Dokumenten können den Titel zeigen, den der Absender eingegeben hat.

![Geöffnete Glocke mit Benachrichtigungen](../screenshots/19-notifications.png)

## Worüber Sie informiert werden

Die Glocke meldet Ereignisse. Aktuelle Probleme wie fehlende Preise oder Messwerte finden Sie in der
Übersicht **Abrechnung** und auf der Seite zur Datenqualität.

| Sie sind | Sie werden informiert, wenn |
|---|---|
| Teilnehmer | Ihnen eine Rechnung gesendet wird, Ihnen ein Dokument zugestellt wird (eine Jahresabrechnung, eine Mitteilung, Ihr Vertrag …), eine Ihrer Rechnungen bezahlt ist oder neue Daten für einen Ihrer Messpunkte eingetroffen sind |
| Verwaltung | ein Import abgeschlossen oder fehlgeschlagen ist (nicht jener, den Sie selbst gestartet haben), Rechnungen für eine Periode erstellt wurden, die Erstellung fehlgeschlagen ist oder die tägliche Prüfung eine neue Datenlücke bei einem zugewiesenen Messpunkt festgestellt hat |

Benachrichtigungen für Teilnehmer erscheinen, sobald die Mitgliedschaft mit Ihrem Konto verknüpft
ist, auch vor deren Startdatum. Benachrichtigungen zu Rechnungen und Dokumenten öffnen **Meine
Dokumente**. Ungelesene Benachrichtigungen zu Importen für denselben Zähler am selben Tag werden
zusammengefasst und nennen den gesamten abgedeckten Zeitraum.

## Tage ohne Messwerte

Klicken Sie auf die Benachrichtigung, um **Datenqualität** für die betroffene Gemeinschaft und den
Zeitraum mit den fehlenden Messwerten zu öffnen. Fehlen am selben Tag bei zwei Messpunkten alle
Messwerte, zählt das als zwei fehlende Tage. Die Meldung zeigt den Stand zum Zeitpunkt der
Prüfung. Ein späterer Import kann die Lücke bereits geschlossen haben.

Unter [Benachrichtigungen für die Verwaltung](06-metering-analysis.md#benachrichtigungen-für-die-verwaltung)
erfahren Sie, was openZEV prüft und wie Sie den
[E-Mail-Versand](10-email-configuration.md#warnmeldungen-bei-messdatenlücken) aktivieren.

## Glocke verwenden

- Wenn Sie eine ungelesene Benachrichtigung auswählen, markiert openZEV sie als gelesen und öffnet
  den zugehörigen Link, sofern vorhanden.
- **Nur ungelesene** erscheint bei mehr als 20 Benachrichtigungen. Beim erneuten Öffnen der Glocke wird der Filter zurückgesetzt.
- Benachrichtigungen zu Importen und zur Rechnungserstellung öffnen die betreffende Gemeinschaft, ohne Ihre Voreinstellung zu ändern.
- **Alle als gelesen markieren** setzt den Zähler zurück. Die Schaltfläche erscheint nur, wenn Sie
  ungelesene Benachrichtigungen haben.
- Schlägt das Laden fehl, wählen Sie **Erneut versuchen**. Bereits geladene Benachrichtigungen
  bleiben bei einem vorübergehenden Verbindungsfehler sichtbar.
- Der Zähler wird bei geöffneter Seite etwa einmal pro Minute aktualisiert.

Benachrichtigungen verschwinden, wenn die betreffende Teilnahme oder der Verwaltungszugriff endet
oder die Gemeinschaft deaktiviert wird. Wird der Zugriff wiederhergestellt, sind die noch
vorhandenen Benachrichtigungen wieder sichtbar. Nach dem Austritt aus einer Gemeinschaft finden Sie
zugestellte Dokumente, die nicht zurückgezogen wurden, unter **Meine Dokumente**.

## Aufbewahrungsdauer

Standardmässig löscht openZEV gelesene Benachrichtigungen 30 Tage nach dem Lesen und ungelesene nach
180 Tagen. Die Einstellungen zur Aufbewahrung finden Sie unter
[Plattformverwaltung](14-admin-console.md).
