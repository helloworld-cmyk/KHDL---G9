Die Daten der Verkehrsdetektion Berlin werden monatsweise als Stundenwerte der fahrspurgenauen Verkehrsdetektoren

** Alte QualitĂ¤tssicherung ** 

In der alten QualitĂ¤tssicherung werden die Stundenwerte fĂ¼r Fahrstreifendetektoren und aggregiert Ă¼ber die Richtungsquerschnitte der StraĂŸen bereitgestellt. 

Jedes csv-Archiv enthĂ¤lt die folgenden Datenfelder:

Detektoren:

detid_15 - ID des Detektors (15-stellige Ziffer).
tag - Datum
stunde - Stunde des Tages (Ortszeit) fĂ¼r die die Messwerte ermittelt wurden (8 => 08:00 - 08:59).
qualitaet - gibt den Anteil der fĂ¼r die Stunde vorliegenden einwandfreien Messintervalle wieder: 1.0 = 100%. Stundenwerte mit weniger als 75% werden nicht berĂ¼cksichtigt
q_kfz_det_hr - Anzahl aller Kraftfahrzeuge in der Stunde.
v_kfz_det_hr - Mittlere Geschwindigkeit [km/h] Ă¼ber alle Kraftfahrzeuge in der Stunde.
q_pkw_det_hr - Anzahl aller Pkw in der Stunde.
v_pkw_det_hr - Mittlere Geschwindigkeit [km/h] Ă¼ber alle Pkw in der Stunde.
q_lkw_det_hr - Anzahl aller Lkw in der Stunde.
v_lkw_det_hr - Mittlere Geschwindigkeit [km/h] Ă¼ber alle Lkw in der Stunde.


Messquerschnitte:

mq_name - ID des Messquerschnitts.
tag - Datum
stunde - Stunde des Tages fĂ¼r die die Messwerte ermittelt wurden (8 => 08:00 - 08:59).		
qualitaet  - Verfahrensbedingt ist dieser Wert immer 1.0, d.h. es lag ein gĂ¼ltiger Stundenwert fĂ¼r alle zu diesem Messquerschnitt gehĂ¶renden Detektoren vor. 
			Fehlen einzelne Detektoren wird kein Wert fĂ¼r den Messquerschnitt gebildet.
q_kfz_mq_hr - Anzahl aller Kraftfahrzeuge in der Stunde.
v_kfz_mq_hr - Mittlere Geschwindigkeit [km/h] Ă¼ber alle Kraftfahrzeuge in der Stunde.
q_pkw_mq_hr - Anzahl aller Pkw in der Stunde.
v_pkw_mq_hr - Mittlere Geschwindigkeit [km/h] Ă¼ber alle Pkw in der Stunde.
q_lkw_mq_hr -  Anzahl aller Lkw in der Stunde.
v_lkw_mq_hr - Mittlere Geschwindigkeit [km/h] Ă¼ber alle Lkw in der Stunde.



** Neue QualitĂ¤tssicherung **

* EnthĂ¤lt Daten der Fahrstreifendetektoren aggregiert auf Stundenwerte.
* BerĂ¼cksichtigt zusĂ¤tzliche QualitĂ¤tskennwerte: Korrelation der Anzahl KFZ auf par
* Fehlende Stunden werden durch Fehlerwerte (NaN) gekennzeichnet.
* Die Daten werden als in einem Monatsarchiv (tgz) als einzelne CSV je Detektor bereitgestellt. Der Detektorname ist in der Verortungstabelle (s.u.) im Datenblatt DET hinterlegt.

Datenfelder:
Datum - Lokales Datum 
Stunde - Stunde des Tages (Ortszeit)
qkfz - Anzahl aller Kraftfahrzeuge in der Stunde
qpkw - Anzahl aller Pkw in der Stunde
qlkw - Anzahl aller Lkw in der Stunde
vkfz - Geschwindigkeit Kfz [km/h]
vpkw - Geschwindigkeit Pkw [km/h]
vlkw - Geschwindigkeit Lkw [km/h]
ZScore_Det0 - Normierte Korrelation zu qkfz des Fahrstreifendetektors Det0
ZScore_Det1 - Normierte Korrelation zu qkfz des Fahrstreifendetektors Det1 (falls vorhanden)
ZScore_Det2	- Normierte Korrelation zu qkfz des Fahrstreifendetektors Det2 (falls vorhanden)
Datapoints_Rel - VollstĂ¤ndigkeit der Datenpunkte
hist_cor - Korrelationswert qkfz zur erwarteten durchschnittlichen Anzahl KFZ fĂ¼r den Tag und die Stunde.





Hinweise: 
* Es kann zu geringen Abweichungen zwischen der Anzahl aller Kraftfahrzeuge (q_kfz_det_hr) und der Summe fĂ¼r PKW (q_pkw_det_hr) und LKW (q_lkw_det_hr) kommen. Dies resultiert aus Rundungsfehlern auf Grund des gewĂ¤hlten Verfahrens.
* Es werden nur Stundenwerte fĂ¼r die Detektoren gebildet, wenn fĂ¼r wenigstens 75% der Messintervalle einer Stunde gĂ¼ltige Daten vorliegen. Ist dies nicht der Fall, dann fehlt der entsprechende Stundenwert im csv-Archiv.
* Liegt fĂ¼r eine Stunde nicht fĂ¼r ALLE Detektoren eines Messquerschnitts ein gĂ¼ltiger Stundenwert vor, wird kein Stundenwert fĂ¼r den Messquerschnitt gebildet.



Die Verortung der Detektoren und die Zuordnung der einzelnen Detektoren zu einem richtungsbezogenen Messquerschnitt findet sich in der Datei Stammdaten_Verkehrsdetektion_Berlin.xlsx.

Dies enthĂ¤lt die folgenden DatenblĂ¤tter:
(1) DET
Zuordnung der Detektor ID (DET_ID15) bzw. des Detektornamens zur ID des Messquerschnitts (MQ_ID15). 
Die Spalte LANE enthĂ¤lt Informationen zur Lage der Fahrspur (HF_R - 1. Spur von rechts auf der Hauptfahrbahn, HR_2vr - 2. Spur von rechts auf der Hauptfahrbahn, ...).

(2) MQ 
Daten des Messquerschnitts mit folgenden Spalten:

MQ_ID15	- ID des Messquerschnitts.
MQ_SHORT_NAME - Kurzname des Messquerschnitts.
POSITION - Name der StraĂŸe.
POSITION_DETAIL	- Beschreibung des StraĂŸenabschnitts.
DIRECTION - Fahrtziel
ORIENTATION	- Fahrtrichtung
X_GK4 - X-Koordinate (GauĂŸ-KrĂ¼ger-4)
Y_GK4 - Y-Koordinate (GauĂŸ-KrĂ¼ger-4)
ANZAHL_DET - Anzahl der zum Messquerschnitt gehĂ¶renden Detektoren.