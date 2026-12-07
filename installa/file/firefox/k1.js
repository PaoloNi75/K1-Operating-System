// K1 — preferenze predefinite di Firefox ESR
// Estensione K1 Schede (locale, non firmata): l'ESR lo permette.
pref("xpinstall.signatures.required", false);
pref("intl.locale.requested", "it");
pref("browser.shell.checkDefaultBrowser", false);
pref("browser.aboutwelcome.enabled", false);
pref("browser.startup.homepage_override.mstone", "ignore");
pref("datareporting.policy.dataSubmissionEnabled", false);
pref("toolkit.telemetry.enabled", false);
// PC vecchio: meno processi, meno memoria
pref("dom.ipc.processCount", 2);
pref("browser.sessionstore.interval", 60000);
pref("browser.tabs.unloadOnLowMemory", true);
// Barra classica del sistema (labwc) con riduci/ingrandisci/chiudi, come le altre finestre
pref("browser.tabs.inTitlebar", 0);
