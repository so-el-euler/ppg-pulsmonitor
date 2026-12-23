%% Messung einlesen
datei = "data/raw/2026-12-23_114005_puls_ldr_watch.csv";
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
title("Rohsignal")
grid on

%% Anfang mit unruhigen Schwankungen abschneiden
startzeit = 5;
roh = daten.raw(t >= startzeit);
t = t(t >= startzeit);

%% Bandpass anwenden
config = jsondecode(fileread("config.json"));
fs = info.measured_rate_hz;
grenzen = [config.bandpass.low_hz config.bandpass.high_hz];
[b, a] = butter(config.bandpass.order, grenzen / (fs/2), "bandpass");
gefiltert = filtfilt(b, a, roh);

%% Gefiltertes Signal zeichnen
figure
plot(t, gefiltert)
xlabel("Zeit in s")
ylabel("ADC-Wert")
title("Puls nach dem Bandpass")
xlim([10 30])
grid on

%% Schläge finden + HZF berechnen
abstand = config.peaks.min_distance_s;
mindesthoehe = std(gefiltert);
[hoehe, zeit] = findpeaks(gefiltert, t, "MinPeakDistance", abstand, "MinPeakProminence", mindesthoehe);
rr = diff(zeit);
hf = 60/ median(rr)
sdnn = std(rr) * 1000
rmssd = sqrt(mean(diff(rr).^2)) * 1000

%% Schläge anzeigen
figure
plot(t, gefiltert)
hold on
plot(zeit, hoehe, "rv")
hold off
xlim([10 30])
xlabel("Zeit in s")
ylabel("ADC-Wert")
title("Herzfrequenz: " + round(hf) + " bpm")
grid on

%% Abbildung speichern
theme(gcf, "light")
exportgraphics(gcf, "docs/figures/puls_ldr.png", "Resolution", 200)
