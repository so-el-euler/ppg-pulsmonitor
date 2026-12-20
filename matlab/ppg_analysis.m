%% Messung einlesen
datei = "data/raw/2026-12-20_145542_lichttest.csv";
daten = readtable(datei);

%% Zeit in Sek, beginnend bei 0
t = (daten.t_ms - daten.t_ms(1)) / 1000;

%% Zeit mit der echten Messrate korrigieren
info = jsondecode(fileread(replace(datei, ".csv", ".json")));
t= t*info.nominal_rate_hz / info.measured_rate_hz;

%% Rohsignal zeichnen
figure
plot(t, daten.raw)
xlabel("Zeit in s")
ylabel("ADC-Wert")
title("Lichttest")
grid on
