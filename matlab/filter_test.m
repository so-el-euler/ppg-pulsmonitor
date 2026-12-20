%% Einstellungen laden
config = jsondecode(fileread("config.json"));
fs = config.sampling_rate_hz;

%% künstlicher Puls
t = (0:1/fs:20)';
puls = 20 * sin(2*pi*1.2*t);
drift = 300* sin(2*pi*0.05*t);
rauschen = 10 * randn(size(t));
signal = 2000 + puls + drift + rauschen;

%% Bandpass
grenzen = [config.bandpass.low_hz config.bandpass.high_hz]
[b, a] = butter(config.bandpass.order, grenzen / (fs/2), "bandpass"); ...
gefiltert = filtfilt(b, a, signal);

%% vorher und nachher zeichnen
figure 
subplot(2,1,1)
plot(t, signal)
title("vorher")
ylabel("ADC-Wert")
grid on

subplot(2,1,2)
plot(t, gefiltert)
xlabel("Zeit in s")
ylabel("ADC-Wert")
grid on
