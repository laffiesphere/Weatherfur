/* The climate view (/climate): why climate matters in a suit, who feels it
   most, how far ahead anyone can see, and every event's place then, now,
   soon and (opened on demand) to 2100 under four scenarios, in the index the
   forecast uses (/api/climate, /api/climate/world, app/climate).

   2026-11-28, first pass: the orange side of the site beside the violet
   crystal ball. Second pass the same day (the user): the Global South must
   stand out; the colours run on to red; the ladder looks like warming
   stripes; event cards compact with graphs; CMIP6 scenarios to 2100 behind
   an expander. 2026-11-29 (the user): the ladder's stripes in the site's
   own blue, violet and orange, not the warming palette, which read as
   "the forecast gets warmer".

   Own strings in both languages (like longrange.js), drawn afresh when the
   language or the suit changes. Charts are plain SVG. ES2018. */
(function () {
  'use strict';

  const STRINGS = {
    en: {
      eyebrow: 'Climate',
      title: 'The climate of your con',
      lead: 'A forecast tells you about one weekend. Climate tells you what that weekend usually brings, and that is changing. For every event on Weatherfur: what its days were like, what they are like now and where they are heading, in the same index the forecast uses.',
      whyTitle: 'Why climate belongs on a weather site for suiters',
      whyNote: 'Warming does not only make days a little warmer. Three things grow faster than the average temperature, and all three matter in a suit.',
      r1Big: '+7 %', r1Small: 'water per °C',
      r1Title: 'Warmer air holds more water',
      r1Text: 'For every degree of warming, air can hold about 7 % more water vapour (the Clausius-Clapeyron relation). More moisture means muggier hours and a higher wet-bulb temperature. In a suit that is the part that hurts: sweat cannot evaporate, so the body cannot cool down.',
      r2Big: '×2.8', r2Small: 'at +1 °C, ×5.6 at +2 °C',
      r2Title: 'Hot extremes rise fastest',
      r2Text: 'A heat extreme that used to come once in ten years now comes 2.8 times as often, after about 1 °C of global warming; at 2 °C it would be 5.6 times (IPCC). Move the whole range of temperatures up a little and the rare hottest days multiply.',
      r3Big: '+7 %', r3Small: 'per °C in a downpour',
      r3Title: 'Downpours get heavier',
      r3Text: 'The extra water comes down again. A once-in-ten-years downpour is already about 7 % heavier and 1.3 times as frequent (IPCC); short cloudbursts can grow even faster. A soaked suit takes a day to dry.',

      southTitle: 'Who feels it most',
      southLead: 'Measured in degrees, the north warms faster: the Arctic and Europe more than the tropics. Measured in what people live through, it is the other way round. Where it is already hot and humid, every extra degree pushes more days past what a body can cool down from. The countries that get the most of it caused the least of it, and have the least to adapt with.',
      southP1: 'Days of dangerous humid heat multiply in South Asia, West Africa and Southeast Asia, while Europe stays close to none.',
      southP2: '3.3 to 3.6 billion people live in places highly vulnerable to climate change. From 2010 to 2020, floods, droughts and storms killed 15 times as many people in highly vulnerable regions as in the least vulnerable ones (IPCC AR6).',
      southP3: 'Where the year-to-year swings are small, as in the tropics, a little warming already leaves the range anyone there has ever known: the new normal arrives there first.',
      metricHeat: 'Dangerous humid heat', metricWarm: 'Warming in °C',
      mapHeat: 'Extra days a year with a heat index above 35 °C, {period}, against 1995 to 2014',
      mapWarm: 'Warming of the yearly mean, {period}, against 1995 to 2014',
      mapSource: 'CMIP6 ensemble median per country, World Bank Climate Change Knowledge Portal. Country means: a big country hides its hot and cool parts.',
      mapWarmNote: 'In degrees the north lights up instead. Both are true; only one of them is about whether people can still cool down.',
      noData: 'no data',
      daysUnit: 'days', days: '{n} days', daysThen: '{n} days a year in 1995 to 2014',
      northGroup: 'Global North, where the cons on this site are',
      southGroup: 'Global South',
      dumbHeat: 'Days a year with a heat index above 35 °C: 1995 to 2014, and {period} under {scenario}',
      warmTag: '{k} warmer',
      warmCol: '°C: how much warmer the country gets',

      ladderTitle: 'How far ahead can anyone see?',
      ladderNote: 'Weather prediction does not stop at ten days, it changes what it can say. Past a month the event page shows a crystal ball. That is a joke about the name, not about the science: sub-seasonal and seasonal prediction are active research, and their skill is real, only small for one place and one week. Climate is the other end: no single day, but odds that are surely moving.',
      rung1Range: 'Up to 10 days', rung1Title: 'Weather forecast',
      rung1Text: 'Hour by hour: when the rain comes, how hot the afternoon gets.',
      rung1Here: 'On Weatherfur: the forecast on every event page', rung1Skill: 'Skill: high',
      rung2Range: '2 to 6 weeks', rung2Title: 'Sub-seasonal',
      rung2Text: 'No single days any more, but weeks warmer or cooler than usual. ECMWF\'s extended range beats climate for temperature to about week 3 or 4.',
      rung2Here: 'On Weatherfur: the long-range outlook and the crystal ball', rung2Skill: 'Skill: some, mostly temperature',
      rung3Range: '1 to 7 months', rung3Title: 'Seasonal',
      rung3Text: 'Whole months, nudged by the oceans and the stratosphere. Over Europe the signal is small, mostly in winter.',
      rung3Here: 'On Weatherfur: the super crystal ball', rung3Skill: 'Skill: small in Europe',
      rung4Range: 'Decades', rung4Title: 'Climate',
      rung4Text: 'Not one weekend, but what weekends at this place and time of year bring, and how that changes as the world warms.',
      rung4Here: 'On Weatherfur: this page', rung4Skill: 'Sure of the direction, less of the amount',

      scoredFor: 'Scored for',
      placesTitle: 'Every event\'s climate',
      placesNote: 'Each event\'s days and a week either side, over the event\'s own hours: {then} and {now} as measured, {soon} from seven climate models. Everything is scored for the suit you pick here.',
      then: 'Then', now: 'Now', soon: 'Soon',
      forecastLink: 'Forecast page',
      sample: 'Sample',
      waiting: 'Fetching this place\'s climate. That happens once and takes a few minutes; this card fills in by itself.',
      failed: 'The climate for this place could not be worked out right now.',
      off: 'The climate view is switched off on this instance.',
      none: 'No event with real dates yet.',
      stripesLabel: 'The event\'s weeks, every year since {from}: each stripe one year, blue cooler and red warmer than {ref}',
      stripesModels: 'models',
      fsiChart: 'Typical {index}',
      headWarm: '{k} warmer by {years}',
      headRange: 'models {lo} to {hi}',
      chipHot: 'hot days {ratio}',
      chipHotNew: 'hot days: {n} in 100, now almost none',
      chipFrost: 'frost nights {a} to {b} in 100',
      chipWater: '{pct} water in the air',
      chipTail: 'hot afternoons {hot}, cool ones {cool}',
      chipIndex: '{index} {a} to {b}',
      more: 'Scenarios to 2100, all numbers, how sure',
      tmax: 'Afternoon high', tmaxNote: 'average',
      tmin: 'Night low', tminNote: 'average',
      summer: 'Summer days', summerNote: '25 °C or more',
      hot: 'Hot days', hotNote: '30 °C or more',
      muggy: 'Muggy days', muggyNote: 'dew point 16 °C or more',
      water: 'Water in the air', waterNote: 'grams per kg of air',
      wet: 'Rainy days', wetNote: '1 mm or more',
      heavy: 'Heavy rain days', heavyNote: '10 mm or more',
      wettest: 'Wettest hour of a year', wettestNote: 'typical, in one hour',
      frost: 'Frost nights', frostNote: 'below 0 °C',
      perHundred: '{n} in 100',
      modelRange: 'models {a} to {b}',
      factName: 'Over the event\'s days',
      rainNote: 'How often it rains is left as it is now. The models on rainy days: {pct} ({n} of {m} drier).',
      checkLine: 'Models against measurements: from {then} to {now} it got {measured} warmer here at this time of year; the models say {models} ({lo} to {hi}).',
      checkOk: 'They get the past about right.',
      checkSlow: 'The real warming was faster than the models: the change ahead may be larger than shown.',
      checkFast: 'The models warmed faster than measured here: the change ahead may be smaller than shown.',
      scenTitle: 'To 2100: it depends on us',
      scenNote: 'Four CMIP6 scenarios, from strong cuts (SSP1-2.6) to more and more emissions (SSP5-8.5). How much it warms comes from the CMIP6 ensemble for {months} in {country}; the shape of it (hot days more than cool ones, nights, humidity) from the daily models above. Shaded: 10th to 90th percentile of the models for the scenario you pick; the ring is the daily models\' own soon.',
      scenLoading: 'Working out the scenarios for this suit (a few seconds).',
      scenNone: 'No scenarios for this country yet.',
      scenTable: 'By 2080 to 2099',
      scenWarm: 'Warmer than now', scenIndex: 'Typical {index}', scenHot: 'Hot days', scenMuggy: 'Muggy days', scenSummer: 'Summer days', scenFrost: 'Frost nights',
      ssp126: 'SSP1-2.6', ssp245: 'SSP2-4.5', ssp370: 'SSP3-7.0', ssp585: 'SSP5-8.5',
      ssp126Name: 'strong cuts', ssp245Name: 'middle road', ssp370Name: 'rivalry', ssp585Name: 'fossil growth',
      methodTitle: 'How this is worked out, and what it cannot do',
      mPeriods: 'The three periods',
      mPeriodsText: 'Then: ERA5 reanalysis, {then}, as measured. Now: ERA5, {now}, the same years the long-range outlook compares with. Soon: {soon}, from seven global climate models of CMIP6 HighResMIP (CMCC-CM2-VHR4, FGOALS-f3-H, HiRAM-SIT-HR, MRI-AGCM3-2-S, EC-Earth3P-HR, MPI-ESM1-2-XR, NICAM16-8S) through the Open-Meteo climate API. They follow a high-emission path; up to 2050 the paths hardly differ.',
      mDelta: 'From the models to your con: the delta method',
      mDelta1: 'The models are not used as they are: a model cell is 25 to 50 km wide and every model has its own biases. Only their change from now to {soon} is used, applied to the measured hours of now.',
      mDelta2: 'Daytime by quantile: a cool day warms by what the models\' cool days warm by, a hot day by what their hot days warm by. That keeps the hot tail the models show.',
      mDelta3: 'Night by the change of the daily minimum; the hours between are blended along the day. Humidity: the dew point moves by the models\' own change.',
      mDelta4: 'Rain: every wet hour is 7 % heavier per degree of warming (Clausius-Clapeyron). How often it rains stays as now, because the models do not agree on it.',
      mDelta5: 'Then every hour is scored exactly as a forecast hour, with your suit. Soon is all models pooled; its range is the models one by one.',
      mScen: 'To 2100',
      mScenText: 'The scenarios scale the daily models\' pattern per degree by how much the CMIP6 ensemble warms the event\'s months in its country (World Bank Climate Change Knowledge Portal, against 1995 to 2014, less the part that has already happened by now). Pattern scaling is standard in impact studies; it is good for the big picture and not for the details of a single year.',
      mLimits: 'What it cannot do',
      mLimit1: 'No single year. Any one con can be cooler than in the 1960s or hotter than the warmest model; this is about the odds.',
      mLimit2: 'Wind, sunshine and clouds stay as now: the models\' changes there are small and uncertain.',
      mLimit3: 'Country means for the scenarios and the map: fine for this scenario against that one, coarse for one venue.',
      mLimit4: 'ERA5 smooths short showers, so its wettest hour is lower than a rain gauge would measure. Compare the periods with each other, not with a gauge.',
      mSources: 'Sources',
    },
    de: {
      eyebrow: 'Klima',
      title: 'Das Klima deiner Con',
      lead: 'Eine Vorhersage sagt dir etwas über ein Wochenende. Das Klima sagt dir, was dieses Wochenende normalerweise bringt, und das verändert sich. Für jedes Event auf Weatherfur: wie seine Tage waren, wie sie heute sind und wohin sie sich bewegen, im selben Index wie die Vorhersage.',
      whyTitle: 'Warum Klima auf eine Wetterseite für Suiter gehört',
      whyNote: 'Erwärmung macht Tage nicht nur ein bisschen wärmer. Drei Dinge wachsen schneller als die Durchschnittstemperatur, und alle drei zählen im Suit.',
      r1Big: '+7 %', r1Small: 'Wasser pro °C',
      r1Title: 'Wärmere Luft hält mehr Wasser',
      r1Text: 'Pro Grad Erwärmung kann die Luft etwa 7 % mehr Wasserdampf aufnehmen (die Clausius-Clapeyron-Beziehung). Mehr Feuchte heißt schwülere Stunden und eine höhere Feuchtkugeltemperatur. Im Suit ist das der Teil, der wehtut: Schweiß kann nicht verdunsten, der Körper kühlt nicht mehr ab.',
      r2Big: '×2,8', r2Small: 'bei +1 °C, ×5,6 bei +2 °C',
      r2Title: 'Hitzeextreme steigen am stärksten',
      r2Text: 'Ein Hitzeextrem, das früher einmal in zehn Jahren kam, kommt nach etwa 1 °C globaler Erwärmung schon 2,8-mal so oft; bei 2 °C wären es 5,6-mal (IPCC). Schiebt man die ganze Temperaturverteilung ein wenig nach oben, vervielfachen sich die seltenen heißesten Tage.',
      r3Big: '+7 %', r3Small: 'pro °C im Starkregen',
      r3Title: 'Starkregen wird heftiger',
      r3Text: 'Das zusätzliche Wasser kommt auch wieder herunter. Ein Starkregen, wie er einmal in zehn Jahren fällt, ist schon heute etwa 7 % heftiger und 1,3-mal so häufig (IPCC); kurze Wolkenbrüche können noch stärker zulegen. Ein durchnässter Suit braucht einen Tag zum Trocknen.',

      southTitle: 'Wen es am härtesten trifft',
      southLead: 'In Grad gemessen erwärmt sich der Norden schneller: die Arktis und Europa stärker als die Tropen. Gemessen an dem, was Menschen erleben, ist es umgekehrt. Wo es schon heiß und feucht ist, schiebt jedes zusätzliche Grad mehr Tage über die Grenze, ab der ein Körper sich nicht mehr abkühlen kann. Die Länder, die am meisten davon abbekommen, haben am wenigsten dazu beigetragen und am wenigsten, um sich anzupassen.',
      southP1: 'Tage mit gefährlicher feuchter Hitze vervielfachen sich in Südasien, Westafrika und Südostasien, während Europa nahe null bleibt.',
      southP2: '3,3 bis 3,6 Milliarden Menschen leben an Orten, die durch den Klimawandel stark verwundbar sind. Von 2010 bis 2020 starben bei Überschwemmungen, Dürren und Stürmen in stark verwundbaren Regionen 15-mal so viele Menschen wie in den am wenigsten verwundbaren (IPCC AR6).',
      southP3: 'Wo die Schwankungen von Jahr zu Jahr klein sind, wie in den Tropen, verlässt schon wenig Erwärmung den Bereich, den dort je jemand erlebt hat: die neue Normalität kommt dort zuerst an.',
      metricHeat: 'Gefährliche feuchte Hitze', metricWarm: 'Erwärmung in °C',
      mapHeat: 'Zusätzliche Tage im Jahr mit Hitzeindex über 35 °C, {period}, gegenüber 1995 bis 2014',
      mapWarm: 'Erwärmung des Jahresmittels, {period}, gegenüber 1995 bis 2014',
      mapSource: 'Median des CMIP6-Ensembles je Land, Climate Change Knowledge Portal der Weltbank. Landesmittel: ein großes Land verbirgt seine heißen und kühlen Teile.',
      mapWarmNote: 'In Grad leuchtet stattdessen der Norden. Beides stimmt; nur eines davon entscheidet, ob Menschen sich noch abkühlen können.',
      noData: 'keine Daten',
      daysUnit: 'Tage', days: '{n} Tage', daysThen: '1995 bis 2014: {n} Tage im Jahr',
      northGroup: 'Globaler Norden, wo die Cons dieser Seite sind',
      southGroup: 'Globaler Süden',
      dumbHeat: 'Tage im Jahr mit Hitzeindex über 35 °C: 1995 bis 2014, und {period} unter {scenario}',
      warmTag: '{k} wärmer',
      warmCol: '°C: so viel wärmer wird das Land',

      ladderTitle: 'Wie weit kann man überhaupt vorausschauen?',
      ladderNote: 'Wettervorhersage hört nicht nach zehn Tagen auf, sie ändert, was sie sagen kann. Ab einem Monat zeigt die Eventseite eine Kristallkugel. Das ist ein Witz über den Namen, nicht über die Wissenschaft: subsaisonale und saisonale Vorhersage sind aktive Forschung, und ihr Können ist echt, nur klein für einen Ort und eine Woche. Klima ist das andere Ende: kein einzelner Tag, aber Wahrscheinlichkeiten, die sich sicher verschieben.',
      rung1Range: 'Bis 10 Tage', rung1Title: 'Wettervorhersage',
      rung1Text: 'Stunde für Stunde: wann der Regen kommt, wie heiß der Nachmittag wird.',
      rung1Here: 'Auf Weatherfur: die Vorhersage auf jeder Eventseite', rung1Skill: 'Güte: hoch',
      rung2Range: '2 bis 6 Wochen', rung2Title: 'Subsaisonal',
      rung2Text: 'Keine einzelnen Tage mehr, aber Wochen wärmer oder kühler als üblich. Die erweiterte Vorhersage des ECMWF schlägt das Klima bei der Temperatur bis etwa Woche 3 oder 4.',
      rung2Here: 'Auf Weatherfur: der Langfristausblick und die Kristallkugel', rung2Skill: 'Güte: etwas, vor allem Temperatur',
      rung3Range: '1 bis 7 Monate', rung3Title: 'Saisonal',
      rung3Text: 'Ganze Monate, angestoßen von den Ozeanen und der Stratosphäre. Über Europa ist das Signal klein, am ehesten im Winter.',
      rung3Here: 'Auf Weatherfur: die Super-Kristallkugel', rung3Skill: 'Güte: gering in Europa',
      rung4Range: 'Jahrzehnte', rung4Title: 'Klima',
      rung4Text: 'Nicht ein Wochenende, sondern was Wochenenden an diesem Ort und zu dieser Jahreszeit bringen, und wie sich das mit der Erwärmung verändert.',
      rung4Here: 'Auf Weatherfur: diese Seite', rung4Skill: 'Sicher in der Richtung, weniger im Betrag',

      scoredFor: 'Bewertet für',
      placesTitle: 'Das Klima jedes Events',
      placesNote: 'Die Tage jedes Events und je eine Woche davor und danach, über die Stunden des Events: {then} und {now} gemessen, {soon} aus sieben Klimamodellen. Alles ist für den Suit bewertet, den du hier wählst.',
      then: 'Damals', now: 'Heute', soon: 'Bald',
      forecastLink: 'Zur Vorhersage',
      sample: 'Beispiel',
      waiting: 'Das Klima für diesen Ort wird geholt. Das passiert einmal und dauert ein paar Minuten; diese Karte füllt sich von selbst.',
      failed: 'Das Klima für diesen Ort lässt sich gerade nicht berechnen.',
      off: 'Die Klimaansicht ist auf dieser Instanz ausgeschaltet.',
      none: 'Noch kein Event mit echtem Datum.',
      stripesLabel: 'Die Wochen des Events, jedes Jahr seit {from}: jeder Streifen ein Jahr, blau kühler und rot wärmer als {ref}',
      stripesModels: 'Modelle',
      fsiChart: 'Typischer {index}',
      headWarm: '{k} wärmer bis {years}',
      headRange: 'Modelle {lo} bis {hi}',
      chipHot: 'heiße Tage {ratio}',
      chipHotNew: 'heiße Tage: {n} von 100, heute fast keine',
      chipFrost: 'Frostnächte {a} auf {b} von 100',
      chipWater: '{pct} Wasser in der Luft',
      chipTail: 'heiße Nachmittage {hot}, kühle {cool}',
      chipIndex: '{index} {a} auf {b}',
      more: 'Szenarien bis 2100, alle Zahlen, wie sicher',
      tmax: 'Nachmittagshöchstwert', tmaxNote: 'Mittel',
      tmin: 'Nächtlicher Tiefstwert', tminNote: 'Mittel',
      summer: 'Sommertage', summerNote: '25 °C oder mehr',
      hot: 'Heiße Tage', hotNote: '30 °C oder mehr',
      muggy: 'Schwüle Tage', muggyNote: 'Taupunkt 16 °C oder mehr',
      water: 'Wasser in der Luft', waterNote: 'Gramm pro kg Luft',
      wet: 'Regentage', wetNote: '1 mm oder mehr',
      heavy: 'Starkregentage', heavyNote: '10 mm oder mehr',
      wettest: 'Nasseste Stunde eines Jahres', wettestNote: 'typisch, in einer Stunde',
      frost: 'Frostnächte', frostNote: 'unter 0 °C',
      perHundred: '{n} von 100',
      modelRange: 'Modelle {a} bis {b}',
      factName: 'Über die Tage des Events',
      rainNote: 'Wie oft es regnet, bleibt wie heute. Die Modelle zu Regentagen: {pct} ({n} von {m} trockener).',
      checkLine: 'Modelle gegen Messung: von {then} bis {now} wurde es hier zu dieser Jahreszeit {measured} wärmer; die Modelle sagen {models} ({lo} bis {hi}).',
      checkOk: 'Die Vergangenheit treffen sie gut.',
      checkSlow: 'Die echte Erwärmung war schneller als in den Modellen: die kommende Änderung kann größer sein als gezeigt.',
      checkFast: 'Die Modelle haben sich hier stärker erwärmt als gemessen: die kommende Änderung kann kleiner sein als gezeigt.',
      scenTitle: 'Bis 2100: es hängt von uns ab',
      scenNote: 'Vier CMIP6-Szenarien, von starken Einsparungen (SSP1-2.6) bis zu immer mehr Emissionen (SSP5-8.5). Wie viel es wärmer wird, kommt aus dem CMIP6-Ensemble für {months} in {country}; die Form (heiße Tage mehr als kühle, Nächte, Feuchte) aus den täglichen Modellen oben. Schattiert: 10. bis 90. Perzentil der Modelle für das gewählte Szenario; der Ring ist das Bald der täglichen Modelle.',
      scenLoading: 'Die Szenarien für diesen Suit werden berechnet (ein paar Sekunden).',
      scenNone: 'Für dieses Land gibt es noch keine Szenarien.',
      scenTable: '2080 bis 2099',
      scenWarm: 'Wärmer als heute', scenIndex: 'Typischer {index}', scenHot: 'Heiße Tage', scenMuggy: 'Schwüle Tage', scenSummer: 'Sommertage', scenFrost: 'Frostnächte',
      ssp126: 'SSP1-2.6', ssp245: 'SSP2-4.5', ssp370: 'SSP3-7.0', ssp585: 'SSP5-8.5',
      ssp126Name: 'starke Einsparungen', ssp245Name: 'Mittelweg', ssp370Name: 'Rivalität', ssp585Name: 'fossiles Wachstum',
      methodTitle: 'Wie das berechnet wird, und was es nicht kann',
      mPeriods: 'Die drei Zeiträume',
      mPeriodsText: 'Damals: ERA5-Reanalyse, {then}, wie gemessen. Heute: ERA5, {now}, dieselben Jahre, mit denen der Langfristausblick vergleicht. Bald: {soon}, aus sieben globalen Klimamodellen von CMIP6 HighResMIP (CMCC-CM2-VHR4, FGOALS-f3-H, HiRAM-SIT-HR, MRI-AGCM3-2-S, EC-Earth3P-HR, MPI-ESM1-2-XR, NICAM16-8S) über die Klima-API von Open-Meteo. Sie folgen einem Pfad mit hohen Emissionen; bis 2050 unterscheiden sich die Pfade kaum.',
      mDelta: 'Von den Modellen zu deiner Con: die Delta-Methode',
      mDelta1: 'Die Modelle werden nicht direkt verwendet: eine Modellzelle ist 25 bis 50 km breit, und jedes Modell hat eigene Fehler. Verwendet wird nur ihre Änderung von heute bis {soon}, angewandt auf die gemessenen Stunden von heute.',
      mDelta2: 'Tagsüber nach Quantilen: ein kühler Tag erwärmt sich so wie die kühlen Tage der Modelle, ein heißer wie ihre heißen. So bleibt das heiße Ende erhalten, das die Modelle zeigen.',
      mDelta3: 'Nachts nach der Änderung des Tagesminimums; die Stunden dazwischen werden über den Tag überblendet. Feuchte: der Taupunkt ändert sich wie in den Modellen.',
      mDelta4: 'Regen: jede nasse Stunde wird pro Grad Erwärmung 7 % stärker (Clausius-Clapeyron). Wie oft es regnet, bleibt wie heute, weil sich die Modelle darin nicht einig sind.',
      mDelta5: 'Dann wird jede Stunde genau wie eine Vorhersagestunde bewertet, mit deinem Suit. Bald sind alle Modelle zusammen; die Spanne sind die Modelle einzeln.',
      mScen: 'Bis 2100',
      mScenText: 'Die Szenarien skalieren das Muster der täglichen Modelle pro Grad mit der Erwärmung, die das CMIP6-Ensemble für die Monate des Events in seinem Land zeigt (Climate Change Knowledge Portal der Weltbank, gegenüber 1995 bis 2014, abzüglich dessen, was bis heute schon passiert ist). Musterskalierung ist in Folgenstudien üblich; gut für das große Bild, nicht für die Einzelheiten eines einzelnen Jahres.',
      mLimits: 'Was es nicht kann',
      mLimit1: 'Kein einzelnes Jahr. Jede einzelne Con kann kühler als in den 1960ern sein oder heißer als das wärmste Modell; es geht um Wahrscheinlichkeiten.',
      mLimit2: 'Wind, Sonne und Wolken bleiben wie heute: die Änderungen der Modelle dort sind klein und unsicher.',
      mLimit3: 'Landesmittel für die Szenarien und die Karte: gut für Szenario gegen Szenario, grob für einen einzelnen Ort.',
      mLimit4: 'ERA5 glättet kurze Schauer, daher ist seine nasseste Stunde niedriger als ein Regenmesser messen würde. Vergleiche die Zeiträume miteinander, nicht mit einem Messgerät.',
      mSources: 'Quellen',
    },
  };

  const lang = () => (window.EFW_I18N && EFW_I18N.getLang() === 'de' ? 'de' : 'en');
  function S(key, vars) {
    const table = STRINGS[lang()] || STRINGS.en;
    let text = table[key] !== undefined ? table[key] : STRINGS.en[key] !== undefined ? STRINGS.en[key] : key;
    if (vars) for (const name of Object.keys(vars)) text = text.split(`{${name}}`).join(vars[name]);
    return text;
  }

  /* ---------- building blocks ---------- */

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }
  /** Text with <b> around {placeholders}: built from nodes, never innerHTML. */
  function rich(tag, className, template, vars) {
    const node = el(tag, className);
    for (const part of template.split(/(\{[a-z]+\})/i)) {
      const m = /^\{([a-z]+)\}$/i.exec(part);
      if (m && vars && vars[m[1]] !== undefined) node.append(el('b', null, vars[m[1]]));
      else if (part) node.append(document.createTextNode(part));
    }
    return node;
  }
  function icon(markup) {
    const span = el('span');
    span.innerHTML = markup; // our own constant drawings only
    return span.firstChild;
  }
  const NS = 'http://www.w3.org/2000/svg';
  function sv(tag, attrs, text) {
    const node = document.createElementNS(NS, tag);
    if (attrs) for (const key of Object.keys(attrs)) node.setAttribute(key, attrs[key]);
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function tip(node, text) {
    node.append(sv('title', null, text));
    return node;
  }
  function pills(options, current, onPick, label) {
    const box = el('div', 'cl-pills');
    box.setAttribute('role', 'group');
    if (label) box.setAttribute('aria-label', label);
    for (const option of options) {
      const button = el('button', `cl-pill${option.color ? ' has-dot' : ''}`, option.label);
      button.type = 'button';
      button.setAttribute('aria-pressed', option.key === current ? 'true' : 'false');
      if (option.color) button.style.setProperty('--pill', option.color);
      if (option.title) button.title = option.title;
      button.addEventListener('click', () => onPick(option.key));
      box.append(button);
    }
    return box;
  }

  /* ---------- numbers ---------- */

  const unitF = () => window.EFW_I18N && EFW_I18N.getUnit && EFW_I18N.getUnit() === 'F';
  const dec = (text) => (lang() === 'de' ? String(text).replace('.', ',') : String(text));
  function temp(c) {
    if (c === null || c === undefined) return '-';
    return window.EFW_I18N ? EFW_I18N.temp(c, 1) : `${c.toFixed(1)} °C`;
  }
  function kelvin(k, sign) {
    if (k === null || k === undefined) return '-';
    const v = unitF() ? k * 1.8 : k;
    const s = sign && v > 0.05 ? '+' : '';
    return `${s}${v.toFixed(1)} °${unitF() ? 'F' : 'C'}`;
  }
  const num = (v, d) => (v === null || v === undefined ? '-' : Number(v).toFixed(d === undefined ? 1 : d));
  const pct = (share) => (share === null || share === undefined ? '-' : `${Math.round(share * 100)}`);
  function signedPct(rel) {
    const v = Math.round(rel * 100);
    return `${v > 0 ? '+' : ''}${v} %`;
  }
  const to = () => (lang() === 'de' ? 'bis' : 'to');
  const yearsText = (span) => (span ? `${span[0]} ${to()} ${span[1]}` : '');
  function dateRange(start, end) {
    try {
      const a = new Date(start);
      const b = new Date(new Date(end).getTime() - 1);
      const loc = lang() === 'de' ? 'de-DE' : 'en-GB';
      const full = { day: 'numeric', month: 'long', year: 'numeric' };
      if (a.toDateString() === b.toDateString()) return a.toLocaleDateString(loc, full);
      return `${a.toLocaleDateString(loc, { day: 'numeric', month: 'long' })} ${to()} ${b.toLocaleDateString(loc, full)}`;
    } catch (error) {
      return '';
    }
  }
  function monthNames(months) {
    const loc = lang() === 'de' ? 'de-DE' : 'en-GB';
    return months.map((m) => new Date(2001, m - 1, 15).toLocaleDateString(loc, { month: 'long' })).join(lang() === 'de' ? ' und ' : ' and ');
  }

  /* ---------- colours ---------- */

  /** Ed Hawkins' warming stripes palette (ColorBrewer Blues and Reds). */
  const STRIPES = ['#08306b', '#08519c', '#2171b5', '#4292c6', '#6baed6', '#9ecae1', '#c6dbef', '#deebf7',
    '#fee0d2', '#fcbba1', '#fc9272', '#fb6a4a', '#ef3b2c', '#cb181d', '#a50f15', '#67000d'];
  /** IPCC AR6 scenario colours; the dark blue lifted so it reads at night. */
  const SSP = { ssp126: '#2f6db5', ssp245: '#f69320', ssp370: '#e3191c', ssp585: '#a3121a' };
  const SSP_ORDER = ['ssp126', 'ssp245', 'ssp370', 'ssp585'];
  /** The world map's steps, light to deep red. */
  const HEAT_STEPS = [1, 5, 15, 30, 60, 90, 120, 160];
  const WARM_STEPS = [0.5, 1, 1.5, 2, 2.5, 3, 4, 5];
  const MAP_COLOURS = ['#fff1e0', '#fee0d2', '#fcbba1', '#fc9272', '#fb6a4a', '#ef3b2c', '#cb181d', '#a50f15', '#67000d'];
  function stepColour(value, steps) {
    if (value === null || value === undefined) return null;
    let n = 0;
    while (n < steps.length && value >= steps[n]) n += 1;
    return MAP_COLOURS[n];
  }

  /* ---------- the suit ---------- */

  const suitToken = () => (window.FW_SUIT ? FW_SUIT.token(FW_SUIT.get()) : '');
  function indexName() {
    try {
      return FW_SUIT.indexName(FW_SUIT.get());
    } catch (error) {
      return 'FSI';
    }
  }
  function suitBar(onPick) {
    const bar = el('div', 'cl-suitbar');
    bar.append(el('span', 'cl-suitbar-label', S('scoredFor')));
    if (!window.FW_SUIT) return bar;
    const current = FW_SUIT.keyOf(FW_SUIT.get());
    const keys = FW_SUIT.ORDER.slice();
    if (current === 'custom') keys.push('custom');
    bar.append(pills(keys.map((key) => ({ key, label: FW_SUIT.presetName(key) })), current, (key) => {
      if (key === 'custom' || key === FW_SUIT.keyOf(FW_SUIT.get())) return;
      FW_SUIT.set(FW_SUIT.PRESETS[key].slice());
      onPick();
    }));
    return bar;
  }

  /* ---------- the head and the reasons ---------- */

  const ICONS = {
    drop: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5c3 4 6 7.2 6 10.6a6 6 0 0 1-12 0c0-3.4 3-6.6 6-10.6Z"/><path d="M9.3 14.6a2.8 2.8 0 0 0 2.6 2.5"/></svg>',
    heat: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 13.6V5a2 2 0 0 1 4 0v8.6a4 4 0 1 1-4 0Z"/><path d="M12 9v6"/><path d="M18 5.5l1.6-1M18.6 9H20.5M18 12.5l1.6 1"/></svg>',
    rain: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 15.5h9.5a3.8 3.8 0 0 0 .5-7.6 5.6 5.6 0 0 0-10.7-1.2A4.4 4.4 0 0 0 7 15.5Z"/><path d="M8.5 18.5l-1 2M12.5 18.5l-1 2M16.5 18.5l-1 2"/></svg>',
    sun: '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2.8v2.2M12 19v2.2M4.2 12H2.8M21.2 12H19M5.5 5.5l1.5 1.5M17 17l1.5 1.5M5.5 18.5L7 17M17 7l1.5-1.5"/></svg>',
  };

  function hero() {
    const box = el('header', 'cl-hero');
    const eyebrow = el('p', 'cl-eyebrow');
    eyebrow.append(icon(ICONS.sun), document.createTextNode(S('eyebrow')));
    const ribbon = el('div', 'cl-hero-stripes');
    ribbon.setAttribute('aria-hidden', 'true');
    for (const colour of STRIPES) {
      const i = el('i');
      i.style.background = colour;
      ribbon.append(i);
    }
    box.append(eyebrow, el('h1', null, S('title')), el('p', 'cl-lead', S('lead')), ribbon);
    return box;
  }

  function reasons() {
    const box = el('section', 'cl-panel');
    box.append(el('h2', 'cl-section-title', S('whyTitle')), el('p', 'cl-section-note', S('whyNote')));
    const grid = el('div', 'cl-reasons');
    for (const [n, name] of [[1, 'drop'], [2, 'heat'], [3, 'rain']]) {
      const card = el('article', 'cl-reason');
      const head = el('div', 'cl-reason-head');
      const badge = el('span', 'cl-reason-icon');
      badge.append(icon(ICONS[name]));
      const big = el('span', 'cl-big', S(`r${n}Big`));
      big.append(el('small', null, S(`r${n}Small`)));
      head.append(badge, big);
      card.append(head, el('h3', null, S(`r${n}Title`)), el('p', null, S(`r${n}Text`)));
      grid.append(card);
    }
    box.append(grid);
    return box;
  }

  /* ---------- who feels it most: the world map ---------- */

  /** Equal Earth (Šavrič, Patterson, Jenny 2018): areas true, shapes kind. */
  function equalEarth(lon, lat) {
    const A1 = 1.340264, A2 = -0.081106, A3 = 0.000893, A4 = 0.003796, M = Math.sqrt(3) / 2;
    const l = (lon * Math.PI) / 180;
    const t = Math.asin(M * Math.sin((lat * Math.PI) / 180));
    const t2 = t * t, t6 = t2 * t2 * t2;
    const x = (l * Math.cos(t)) / (M * (A1 + 3 * A2 * t2 + t6 * (7 * A3 + 9 * A4 * t2)));
    const y = t * (A1 + A2 * t2 + t6 * (A3 + A4 * t2));
    return [x, y];
  }
  // Antarctica is left out, the south is cut at 58 degrees.
  const MAP_W = 960, MAP_SCALE = 176, MAP_Y0 = 1.3175;
  const MAP_H = Math.ceil((MAP_Y0 - equalEarth(0, -58)[1]) * MAP_SCALE) + 2;
  const project = (lon, lat) => {
    const p = equalEarth(lon, Math.max(-58, lat));
    return `${(MAP_W / 2 + p[0] * MAP_SCALE).toFixed(1)} ${((MAP_Y0 - p[1]) * MAP_SCALE + 1).toFixed(1)}`;
  };

  let shapes = null;
  function loadShapes() {
    if (shapes) return Promise.resolve(shapes);
    return fetch('/vendor/world.countries.json').then((r) => (r.ok ? r.json() : null)).catch(() => null).then((body) => {
      if (!body) return null;
      shapes = body.countries.map((country) => {
        let d = '';
        for (const ring of country.rings) {
          for (let n = 0; n < ring.length; n += 2) d += `${n ? 'L' : 'M'}${project(ring[n], ring[n + 1])}`;
          d += 'Z';
        }
        return { iso: country.iso, name: country.name, de: country.de, d };
      });
      return shapes;
    });
  }
  function outline() {
    const pts = [];
    for (let lat = -58; lat <= 90; lat += 2) pts.push(project(180, lat));
    for (let lat = 90; lat >= -58; lat -= 2) pts.push(project(-180, lat));
    return `M${pts.join('L')}Z`;
  }

  const NORTH = ['DEU', 'SWE', 'POL', 'GBR', 'FRA', 'USA', 'CAN', 'JPN'];
  const SOUTH = ['BGD', 'IND', 'PAK', 'NGA', 'GHA', 'IDN', 'PHL', 'BRA'];
  const southState = { metric: 'heat', scenario: 'ssp245', period: '2080-2099' };

  function southSection() {
    const box = el('section', 'cl-panel cl-south');
    const h = el('h2', 'cl-section-title', S('southTitle'));
    box.append(h);
    const intro = el('div', 'cl-south-intro');
    const points = el('ul', 'cl-south-points');
    for (const key of ['southP1', 'southP2', 'southP3']) points.append(el('li', null, S(key)));
    intro.append(el('p', 'cl-south-lead', S('southLead')), points);
    box.append(intro);
    const slot = el('div', 'cl-south-body');
    const wait = el('div', 'cl-waiting');
    wait.append(el('span', 'cl-spinner'));
    slot.append(wait);
    box.append(slot);
    Promise.all([api('/api/climate/world'), loadShapes()]).then(([world, countries]) => {
      slot.innerHTML = '';
      if (!world || !world.available || !countries) {
        slot.append(el('p', 'cl-check', S('failed')));
        return;
      }
      const draw = () => {
        slot.innerHTML = '';
        const row = el('div', 'cl-south-grid');
        row.append(worldMap(world, countries), dumbbells(world, countries));
        slot.append(southControls(draw), row);
      };
      draw();
    });
    return box;
  }

  function southControls(redraw) {
    const row = el('div', 'cl-controls');
    row.append(pills([{ key: 'heat', label: S('metricHeat') }, { key: 'warm', label: S('metricWarm') }], southState.metric, (key) => { southState.metric = key; redraw(); }));
    row.append(pills(SSP_ORDER.map((key) => ({ key, label: S(key), title: S(`${key}Name`), color: SSP[key] })), southState.scenario, (key) => { southState.scenario = key; redraw(); }));
    row.append(pills([{ key: '2040-2059', label: `2040 ${to()} 2059` }, { key: '2080-2099', label: `2080 ${to()} 2099` }], southState.period, (key) => { southState.period = key; redraw(); }));
    return row;
  }

  function periodText() {
    return `${southState.period.replace('-', ` ${to()} `)}, ${S(southState.scenario)}`;
  }

  function worldMap(world, countries) {
    const metric = southState.metric;
    const steps = metric === 'heat' ? HEAT_STEPS : WARM_STEPS;
    const key = `${southState.scenario}/${southState.period}`;
    const wrap = el('figure', 'cl-map');
    const title = S(metric === 'heat' ? 'mapHeat' : 'mapWarm', { period: periodText() });
    const svg = sv('svg', { viewBox: `0 0 ${MAP_W} ${MAP_H}`, role: 'img', class: 'cl-map-svg', 'aria-label': title });
    svg.append(sv('path', { d: outline(), class: 'cl-map-sea' }));
    for (const country of countries) {
      const entry = world.countries[country.iso];
      const value = entry ? (metric === 'heat' ? entry.hi35[key] : entry.warming[key]) : null;
      const fill = stepColour(value, steps);
      const zero = fill === MAP_COLOURS[0];
      const path = sv('path', { d: country.d, class: `cl-map-land${fill ? '' : ' is-empty'}${zero ? ' is-zero' : ''}` });
      if (fill && !zero) path.setAttribute('fill', fill);
      const name = lang() === 'de' ? country.de : country.name;
      let said = `${name}: ${S('noData')}`;
      if (value !== null && value !== undefined) {
        said = metric === 'heat'
          ? `${name}: +${S('days', { n: Math.round(value) })}. ${S('daysThen', { n: Math.round(entry.hi35_then || 0) })}`
          : `${name}: ${kelvin(value, true)}`;
      }
      svg.append(tip(path, said));
    }
    wrap.append(svg);
    const legend = el('div', 'cl-map-legend');
    const bar = el('div', 'cl-map-scale');
    MAP_COLOURS.forEach((colour, n) => {
      const cell = el('span', n ? null : 'is-zero');
      if (n) cell.style.background = colour;
      cell.append(el('small', null, n ? dec(steps[n - 1]) : '0'));
      bar.append(cell);
    });
    legend.append(bar, el('span', 'cl-map-unit', metric === 'heat' ? S('daysUnit') : '°C'));
    const caption = el('figcaption');
    caption.append(el('b', null, title), legend, el('span', 'cl-map-source', S('mapSource')));
    if (metric === 'warm') caption.append(el('span', 'cl-map-note', S('mapWarmNote')));
    wrap.append(caption);
    return wrap;
  }

  /** Then and later, per country: a dot, a bar, a dot. */
  function dumbbells(world, countries) {
    const names = {};
    for (const c of countries) names[c.iso] = lang() === 'de' ? c.de : c.name;
    const key = `${southState.scenario}/${southState.period}`;
    const rows = [];
    let top = 1;
    for (const iso of NORTH.concat(SOUTH)) {
      const entry = world.countries[iso];
      if (!entry) continue;
      const then = entry.hi35_then || 0;
      const soon = then + Math.max(0, entry.hi35[key] || 0);
      top = Math.max(top, soon);
      rows.push({ iso, then, soon, warm: entry.warming[key], south: SOUTH.indexOf(iso) >= 0 });
    }
    const box = el('figure', 'cl-dumb');
    box.append(el('figcaption', null, S('dumbHeat', { period: southState.period.replace('-', ` ${to()} `), scenario: S(southState.scenario) })));
    const key2 = el('p', 'cl-dumb-key');
    key2.append(el('i', 'cl-dumb-then is-key'), document.createTextNode(` 1995 ${to()} 2014  `));
    const later = el('i', 'cl-dumb-soon is-key');
    later.style.background = SSP[southState.scenario];
    key2.append(later, document.createTextNode(` ${southState.period.replace('-', ` ${to()} `)}  `), el('span', 'cl-dumb-warm', S('warmCol')));
    box.append(key2);
    const max = Math.max(50, Math.ceil(top / 50) * 50);
    for (const south of [false, true]) {
      const block = el('div', `cl-dumb-group${south ? ' is-south' : ''}`);
      block.append(el('p', 'cl-dumb-head', S(south ? 'southGroup' : 'northGroup')));
      for (const row of rows.filter((r) => r.south === south)) {
        const line = el('div', 'cl-dumb-row');
        line.append(el('span', 'cl-dumb-name', names[row.iso] || row.iso));
        const track = el('span', 'cl-dumb-track');
        const bar = el('i', 'cl-dumb-span');
        bar.style.left = `${(row.then / max) * 100}%`;
        bar.style.width = `${((row.soon - row.then) / max) * 100}%`;
        bar.style.background = SSP[southState.scenario];
        const a = el('i', 'cl-dumb-then');
        a.style.left = `${(row.then / max) * 100}%`;
        const b = el('i', 'cl-dumb-soon');
        b.style.left = `${(row.soon / max) * 100}%`;
        b.style.background = SSP[southState.scenario];
        track.append(bar, a, b);
        line.append(track, el('span', 'cl-dumb-value', `${Math.round(row.then)} → ${Math.round(row.soon)}`));
        const warm = el('span', 'cl-dumb-warm', kelvin(row.warm, true));
        warm.title = S('warmTag', { k: kelvin(row.warm, true) });
        line.append(warm);
        block.append(line);
      }
      box.append(block);
    }
    return box;
  }

  /* ---------- how far ahead: stripes in the site's own colours ----------
     The stripe look of the warming stripes, but not their palette: blue to
     red there means cold to warm, and on this ladder it would say the far
     future is warmer, not that it is a different kind of answer. The site's
     own colours instead: the forecast's blue, the crystal ball's violet,
     the climate's orange. Each rung's centre sits on its colour; the
     stripes in between move from one to the next. */

  /* Hue, saturation, lightness, blended round the colour wheel (violet runs
     on through magenta and pink into orange, rather than through the dull
     rose a straight mix of the two makes). Hues past 360 are that wheel
     turning on. */
  const LADDER_ANCHORS = [
    [1.5, [216, 100, 72]], // the forecast: the site's blue (--blue, #6fa8ff)
    [5.5, [238, 92, 71]], // sub-seasonal: blue into violet
    [9.5, [258, 90, 66]], // seasonal, the super crystal ball (--lr-violet, #8b5cf6)
    [13.5, [385, 95, 53]], // climate (--cl-orange, #f97316; hue 25)
  ];
  /* A fixed wobble in lightness, stripe by stripe: what makes it read as
     stripes rather than one smooth band. The same every time. */
  const LADDER_WOBBLE = [4, -5, 6, -2, 4, -6, 1, 5, -4, 3, -6, 3, -3, 5, -4, 2];

  const hsl = (h, sat, light) => `hsl(${Math.round(h % 360)} ${Math.round(sat)}% ${Math.round(light)}%)`;

  function ladderRungColour(i) {
    const c = LADDER_ANCHORS[i][1];
    return hsl(c[0], c[1], c[2]);
  }

  function ladderColour(k) {
    let a = LADDER_ANCHORS[0];
    let b = LADDER_ANCHORS[LADDER_ANCHORS.length - 1];
    if (k <= a[0]) b = a;
    else if (k >= b[0]) a = b;
    else {
      for (let i = 1; i < LADDER_ANCHORS.length; i += 1) {
        if (k <= LADDER_ANCHORS[i][0]) {
          a = LADDER_ANCHORS[i - 1];
          b = LADDER_ANCHORS[i];
          break;
        }
      }
    }
    const t = b[0] === a[0] ? 0 : (k - a[0]) / (b[0] - a[0]);
    const c = a[1].map((v, i) => v + (b[1][i] - v) * t);
    return hsl(c[0], c[1], c[2] + LADDER_WOBBLE[k % LADDER_WOBBLE.length]);
  }

  function ladder() {
    const box = el('section', 'cl-ladder-wrap');
    box.append(el('h2', 'cl-section-title', S('ladderTitle')), el('p', 'cl-section-note', S('ladderNote')));
    const row = el('div', 'cl-ladder');
    // Four stripes per rung, blue through violet to orange across the four.
    const rungs = [['forecast', 4, 0], ['subseasonal', 2, 4], ['seasonal', 1, 8], ['climate', 4, 12]];
    rungs.forEach(([kind, skill, first], i) => {
      const n = i + 1;
      const card = el('article', `cl-rung is-${kind}`);
      const band = el('div', 'cl-rung-stripes');
      band.setAttribute('aria-hidden', 'true');
      for (let k = 0; k < 4; k += 1) {
        const s = el('i');
        s.style.background = ladderColour(first + k);
        band.append(s);
      }
      // The rung's own colour (its tint and skill marks): its centre, unwobbled.
      card.style.setProperty('--rung', ladderRungColour(i));
      card.append(band);
      const inner = el('div', 'cl-rung-body');
      inner.append(el('span', 'cl-rung-range', S(`rung${n}Range`)), el('h3', null, S(`rung${n}Title`)), el('p', null, S(`rung${n}Text`)));
      const meter = el('div', 'cl-skill');
      meter.setAttribute('aria-hidden', 'true');
      for (let k = 0; k < 4; k += 1) meter.append(el('i', k < skill ? 'on' : null));
      inner.append(meter, el('span', 'cl-skill-label', S(`rung${n}Skill`)), el('p', 'cl-here', S(`rung${n}Here`)));
      card.append(inner);
      row.append(card);
    });
    box.append(row);
    return box;
  }

  /* ---------- one place ---------- */

  let SCALE = [];
  function bandOf(score) {
    for (const band of SCALE) if (score >= band.min) return band;
    return SCALE[SCALE.length - 1] || { color: '#888', label: '' };
  }
  function byKey(periods) {
    const out = {};
    for (const period of periods || []) out[period.key] = period;
    return out;
  }

  let hatchId = 0;
  /** The event season's own warming stripes, and the models' soon. */
  function stripesChart(result) {
    const st = result.stripes;
    if (!st || !st.years || st.years.length < 10 || st.reference === null) return null;
    const box = el('figure', 'cl-stripes');
    const values = st.t;
    const ref = st.reference;
    const base = values.filter((v, n) => st.years[n] >= 1961 && st.years[n] <= 1990);
    const pool = base.length >= 10 ? base : values;
    const mean = pool.reduce((a, b) => a + b, 0) / pool.length;
    const sd = Math.sqrt(pool.reduce((a, b) => a + (b - mean) * (b - mean), 0) / Math.max(1, pool.length - 1)) || 1;
    const colour = (t) => {
      // Hawkins: the 16 colours span +-2.6 standard deviations around the reference.
      const z = (t - ref) / (2.6 * sd);
      return STRIPES[Math.max(0, Math.min(15, Math.floor((z + 1) * 8)))];
    };
    const soonYears = st.soon_years ? st.soon_years[1] - st.soon_years[0] + 1 : 15;
    const gap = 2;
    const width = st.years.length + gap + soonYears;
    const svg = sv('svg', { viewBox: `0 0 ${width} 10`, preserveAspectRatio: 'none', class: 'cl-stripes-svg', role: 'img' });
    svg.setAttribute('aria-label', S('stripesLabel', { from: st.years[0], ref: yearsText(st.reference_years || [st.years[0], st.years[st.years.length - 1]]) }));
    hatchId += 1;
    const id = `cl-hatch-${hatchId}`;
    const defs = sv('defs');
    const pattern = sv('pattern', { id, width: 1.6, height: 1.6, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' });
    pattern.append(sv('rect', { width: 0.45, height: 1.6, fill: 'rgba(255,255,255,0.28)' }));
    defs.append(pattern);
    svg.append(defs);
    st.years.forEach((year, n) => {
      svg.append(tip(sv('rect', { x: n, y: 0, width: 1.05, height: 10, fill: colour(values[n]) }), `${year}: ${temp(values[n])}`));
    });
    if (st.soon !== null && st.soon !== undefined) {
      const x = st.years.length + gap;
      svg.append(tip(sv('rect', { x, y: 0, width: soonYears, height: 10, fill: colour(st.soon) }), `${yearsText(st.soon_years)}: ${temp(st.soon)} (${S('stripesModels')})`));
      svg.append(sv('rect', { x, y: 0, width: soonYears, height: 10, fill: `url(#${id})`, 'pointer-events': 'none' }));
    }
    box.append(svg);
    const axis = el('div', 'cl-stripes-axis');
    axis.style.gridTemplateColumns = `${st.years.length}fr ${gap}fr ${soonYears}fr`;
    const measured = el('span', 'is-measured');
    measured.append(el('span', null, `${st.years[0]}`), el('span', null, `${st.years[st.years.length - 1]}`));
    axis.append(measured, el('span'), el('span', 'is-soon', `${st.soon_years ? st.soon_years.join('-') : ''}`));
    box.append(axis);
    box.title = S('stripesLabel', { from: st.years[0], ref: yearsText(st.reference_years || [st.years[0], st.years[st.years.length - 1]]) });
    return box;
  }

  /** The index on a time axis over the bands: then, now, soon, and with
   *  ``scen`` the four scenarios to 2100. */
  function fsiChart(result, scen) {
    const periods = byKey(result.periods);
    const W = 440, H = scen ? 220 : 168, L = 26, R = 12, T = 14, B = 22;
    const x0 = scen ? 1995 : 1960, x1 = scen ? 2100 : 2052;
    const mid = (span) => (span[0] + span[1]) / 2;
    const points = [];
    for (const key of ['then', 'now', 'soon']) {
      const p = periods[key];
      if (!p || !p.stats || p.stats.median === null || p.stats.median === undefined) continue;
      if (scen && key === 'then') continue;
      const range = key === 'soon' ? (p.range && p.range.median) : [p.stats.p25, p.stats.p75];
      points.push({ key, x: mid(p.years), y: p.stats.median, range });
    }
    let lo = 10;
    for (const p of points) lo = Math.min(lo, p.y, p.range && p.range[0] !== null ? p.range[0] : p.y);
    if (scen) {
      for (const k of SSP_ORDER) for (const row of scen.scenarios[k]) for (const key of Object.keys(row.fsi)) if (row.fsi[key] !== null) lo = Math.min(lo, row.fsi[key]);
    }
    const yMin = Math.max(0, Math.min(Math.floor(lo - 0.6), 7));
    const X = (v) => L + ((v - x0) / (x1 - x0)) * (W - L - R);
    const Y = (v) => T + ((10 - v) / (10 - yMin)) * (H - T - B);
    const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'cl-fsi-svg', role: 'img', 'aria-label': S('fsiChart', { index: indexName() }) });
    SCALE.forEach((band, n) => {
      const top = n ? SCALE[n - 1].min : 10;
      if (top <= yMin) return;
      const bottom = Math.max(band.min, yMin);
      svg.append(sv('rect', { x: L, y: Y(top), width: W - L - R, height: Math.max(0, Y(bottom) - Y(top)), fill: band.color, opacity: 0.14 }));
    });
    const stepY = 10 - yMin > 5 ? 2 : 1;
    for (let v = 10; v >= yMin; v -= stepY) {
      svg.append(sv('line', { x1: L, x2: W - R, y1: Y(v), y2: Y(v), class: 'cl-grid' }));
      svg.append(sv('text', { x: L - 5, y: Y(v) + 3.5, class: 'cl-axis', 'text-anchor': 'end' }, `${v}`));
    }
    const ticks = scen ? [2000, 2025, 2050, 2075, 2100] : [1960, 1980, 2000, 2020, 2040];
    for (const t of ticks) svg.append(sv('text', { x: X(t), y: H - 6, class: 'cl-axis', 'text-anchor': 'middle' }, `${t}`));
    const now = points.find((p) => p.key === 'now');
    if (scen && now) {
      const pick = scen.pick || 'ssp245';
      const rows = scen.scenarios[pick];
      let d = `M${X(now.x)} ${Y(now.y)}`;
      for (const r of rows) d += `L${X(r.middle)} ${Y(Math.min(r.fsi.p10, r.fsi.p90))}`;
      for (let n = rows.length - 1; n >= 0; n -= 1) d += `L${X(rows[n].middle)} ${Y(Math.max(rows[n].fsi.p10, rows[n].fsi.p90))}`;
      svg.append(sv('path', { d: `${d}Z`, fill: SSP[pick], opacity: 0.2 }));
      for (const k of SSP_ORDER.filter((s) => s !== pick).concat([pick])) {
        let line = `M${X(now.x)} ${Y(now.y)}`;
        for (const r of scen.scenarios[k]) line += `L${X(r.middle)} ${Y(r.fsi.median)}`;
        const last = scen.scenarios[k][scen.scenarios[k].length - 1];
        const strong = k === pick;
        svg.append(tip(sv('path', { d: line, fill: 'none', stroke: SSP[k], 'stroke-width': strong ? 3 : 1.6, opacity: strong ? 1 : 0.75, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }), `${S(k)}: ${num(last.fsi.median)}`));
        svg.append(sv('circle', { cx: X(last.middle), cy: Y(last.fsi.median), r: strong ? 3.6 : 2.4, fill: SSP[k] }));
        if (strong) svg.append(sv('text', { x: X(last.middle) - 6, y: Y(last.fsi.median) - 7, class: 'cl-fsi-label', 'text-anchor': 'end' }, num(last.fsi.median)));
      }
    } else if (points.length) {
      svg.append(sv('path', { d: points.map((p, n) => `${n ? 'L' : 'M'}${X(p.x)} ${Y(p.y)}`).join(''), class: 'cl-fsi-line' }));
    }
    for (const p of points) {
      if (scen && p.key === 'soon') {
        svg.append(tip(sv('circle', { cx: X(p.x), cy: Y(p.y), r: 4, class: 'cl-fsi-ring' }), `${S('soon')} ${yearsText(periods.soon.years)}: ${num(p.y)}`));
        continue;
      }
      if (p.range && p.range[0] !== null && p.range[1] !== null && p.range[0] !== undefined) {
        svg.append(sv('line', { x1: X(p.x), x2: X(p.x), y1: Y(p.range[0]), y2: Y(p.range[1]), class: 'cl-fsi-whisker' }));
      }
      svg.append(tip(sv('circle', { cx: X(p.x), cy: Y(p.y), r: 6.5, fill: bandOf(p.y).color, class: `cl-fsi-dot is-${p.key}` }), `${S(p.key)} ${yearsText(periods[p.key].years)}: ${num(p.y)}`));
      svg.append(sv('text', { x: X(p.x), y: Y(p.y) - 11, class: 'cl-fsi-label', 'text-anchor': 'middle' }, num(p.y)));
    }
    const figure = el('figure', 'cl-fsi');
    figure.append(el('figcaption', null, S('fsiChart', { index: indexName() })), svg);
    return figure;
  }

  const FACTS = [
    { key: 'tmax_mean', name: 'tmax', kind: 'temp' },
    { key: 'tmin_mean', name: 'tmin', kind: 'temp' },
    { key: 'summer_days', name: 'summer', kind: 'share', optional: true },
    { key: 'hot_days', name: 'hot', kind: 'share', optional: true },
    { key: 'frost_days', name: 'frost', kind: 'share', optional: true },
    { key: 'muggy_days', name: 'muggy', kind: 'share', optional: true },
    { key: 'humidity_gkg', name: 'water', kind: 'amount' },
    { key: 'wet_days', name: 'wet', kind: 'share' },
    { key: 'heavy_rain_days', name: 'heavy', kind: 'share' },
    { key: 'wettest_hour', name: 'wettest', kind: 'mm' },
  ];
  /** What the compact card shows as bars: the first four that say something here. */
  const BAR_FACTS = ['hot_days', 'summer_days', 'muggy_days', 'frost_days', 'humidity_gkg', 'heavy_rain_days', 'tmax_mean'];

  function factValue(kind, v) {
    if (v === null || v === undefined) return '-';
    if (kind === 'temp') return temp(v);
    if (kind === 'share') return S('perHundred', { n: pct(v) });
    if (kind === 'amount') return `${dec(num(v))} g/kg`;
    return EFW_I18N.getRain() === 'in' ? EFW_I18N.rain(num(v)) : `${dec(num(v))} mm`;
  }

  function factBars(result) {
    const periods = byKey(result.periods);
    const order = ['then', 'now', 'soon'].filter((k) => periods[k]);
    const box = el('div', 'cl-bars');
    let shown = 0;
    for (const key of BAR_FACTS) {
      if (shown >= 4) break;
      const fact = FACTS.find((f) => f.key === key);
      const values = order.map((k) => (periods[k].facts || {})[key]);
      if (fact.kind === 'share' && values.every((v) => !v || v < 0.01)) continue;
      shown += 1;
      const max = Math.max.apply(null, values.map((v) => Math.abs(v || 0))) || 1;
      const row = el('div', 'cl-bar-row');
      const name = el('p', 'cl-bar-name', S(fact.name));
      name.append(el('small', null, EFW_I18N.rainText(S(`${fact.name}Note`))));
      row.append(name);
      order.forEach((k, n) => {
        const line = el('div', `cl-bar is-${k}`);
        const track = el('span', 'cl-bar-track');
        const fill = el('i');
        fill.style.width = `${Math.max(1.5, (Math.abs(values[n] || 0) / max) * 100)}%`;
        track.append(fill);
        line.append(el('span', 'cl-bar-key', S(k)), track, el('span', 'cl-bar-value', factValue(fact.kind, values[n])));
        row.append(line);
      });
      box.append(row);
    }
    return box;
  }

  function chips(result) {
    const periods = byKey(result.periods);
    const now = periods.now, soon = periods.soon;
    const change = result.change || {};
    const box = el('div', 'cl-chips');
    if (!now || !soon) return box;
    const head = rich('p', 'cl-headline', S('headWarm'), { k: kelvin(change.warming_k, true), years: yearsText(soon.years) });
    head.append(el('span', 'cl-headline-range', S('headRange', { lo: kelvin(change.warming_range_k[0], true), hi: kelvin(change.warming_range_k[1], true) })));
    box.append(head);
    const list = el('div', 'cl-chip-row');
    const add = (template, vars, hot) => list.append(rich('span', `cl-chip${hot ? ' is-hot' : ''}`, template, vars));
    const fn = now.facts || {}, fs = soon.facts || {};
    if (now.stats && soon.stats && now.stats.median !== null && num(now.stats.median) !== num(soon.stats.median)) add(S('chipIndex'), { index: indexName(), a: num(now.stats.median), b: num(soon.stats.median) }, soon.stats.median < now.stats.median - 0.15);
    if (fs.hot_days >= 0.01) {
      if (fn.hot_days >= 0.01) add(S('chipHot'), { ratio: `×${dec(num(fs.hot_days / fn.hot_days))}` }, true);
      else add(S('chipHotNew'), { n: pct(fs.hot_days) }, true);
    } else if (fn.frost_days >= 0.05) {
      add(S('chipFrost'), { a: pct(fn.frost_days), b: pct(fs.frost_days) });
    }
    if (fn.humidity_gkg && fs.humidity_gkg) add(S('chipWater'), { pct: signedPct(fs.humidity_gkg / fn.humidity_gkg - 1) });
    if (change.hot_day_k - change.cool_day_k >= 0.4) add(S('chipTail'), { hot: kelvin(change.hot_day_k, true), cool: kelvin(change.cool_day_k, true) }, true);
    box.append(list);
    return box;
  }

  function factDelta(kind, a, b) {
    if (a === null || a === undefined || b === null || b === undefined) return null;
    let text = '';
    let up = b > a;
    if (kind === 'temp') {
      if (Math.abs(b - a) < 0.05) return null;
      text = kelvin(b - a, true);
    } else if (kind === 'share') {
      if (Math.abs(b - a) < 0.005) return null;
      if (a >= 0.02 && Math.abs(b / a - 1) < 0.05) return null;
      text = a >= 0.02 ? `×${dec(num(b / a))}` : `${b > a ? '+' : ''}${Math.round((b - a) * 100)}`;
    } else {
      if (!a) return null;
      const rel = b / a - 1;
      if (Math.abs(rel) < 0.005) return null;
      text = signedPct(rel);
      up = rel > 0;
    }
    return el('span', `cl-delta ${up ? 'is-up' : 'is-down'}`, text);
  }

  function factsTable(result) {
    const periods = byKey(result.periods);
    const order = ['then', 'now', 'soon'].filter((k) => periods[k]);
    const wrap = el('div', 'cl-facts-wrap');
    const table = el('table', 'cl-facts');
    const hr = el('tr');
    hr.append(el('th', null, S('factName')));
    for (const key of order) hr.append(el('th', `is-${key}`, `${S(key)} ${yearsText(periods[key].years)}`));
    const head = el('thead');
    head.append(hr);
    table.append(head);
    const body = el('tbody');
    for (const fact of FACTS) {
      const values = order.map((k) => (periods[k].facts || {})[fact.key]);
      if (fact.optional && values.every((v) => !v || v < 0.005)) continue;
      const tr = el('tr');
      const name = el('td', 'cl-fact-name', S(fact.name));
      name.append(el('small', null, EFW_I18N.rainText(S(`${fact.name}Note`))));
      tr.append(name);
      order.forEach((key, i) => {
        const td = el('td', `is-${key}`, factValue(fact.kind, values[i]));
        if (key === 'soon' && periods.now) {
          const delta = factDelta(fact.kind, (periods.now.facts || {})[fact.key], values[i]);
          if (delta) td.append(delta);
          const spread = periods.soon.range && periods.soon.range.facts ? periods.soon.range.facts[fact.key] : null;
          if (spread && factValue(fact.kind, spread[0]) !== factValue(fact.kind, spread[1])) {
            td.append(el('small', null, S('modelRange', { a: factValue(fact.kind, spread[0]), b: factValue(fact.kind, spread[1]) })));
          }
        }
        tr.append(td);
      });
      body.append(tr);
    }
    table.append(body);
    wrap.append(table);
    return wrap;
  }

  function checkLines(result) {
    const out = [];
    const change = result.change || {};
    if (change.wet_days !== null && change.wet_days !== undefined) {
      out.push(el('p', 'cl-check', S('rainNote', { pct: signedPct(change.wet_days), n: change.wet_days_drier_models, m: change.models })));
    }
    const check = result.check;
    const periods = byKey(result.periods);
    if (check && periods.then) {
      const p = rich('p', 'cl-check', S('checkLine'), {
        then: yearsText(periods.then.years),
        now: yearsText(periods.now.years),
        measured: kelvin(check.measured_k, false),
        models: kelvin(check.models_k, false),
        lo: kelvin(check.models_range_k[0], false),
        hi: kelvin(check.models_range_k[1], false),
      });
      let verdict = 'checkOk';
      if (check.measured_k > check.models_range_k[1] + 0.2) verdict = 'checkSlow';
      else if (check.measured_k < check.models_range_k[0] - 0.2) verdict = 'checkFast';
      p.append(document.createTextNode(` ${S(verdict)}`));
      out.push(p);
    }
    return out;
  }

  /* ---------- to 2100, opened on demand ---------- */

  const scenCache = {};

  function scenarioBlock(place, result) {
    const box = el('section', 'cl-scen');
    box.append(el('h4', null, S('scenTitle')));
    const slot = el('div');
    const wait = el('div', 'cl-waiting');
    wait.append(el('span', 'cl-spinner'), el('span', null, S('scenLoading')));
    slot.append(wait);
    box.append(slot);
    const key = `${place.slug}|${suitToken()}|${lang()}`;
    const got = scenCache[key]
      ? Promise.resolve(scenCache[key])
      : api(`/api/climate?event=${encodeURIComponent(place.slug)}&scenarios=1&lang=${lang()}&suit=${encodeURIComponent(suitToken())}`);
    Promise.all([got, loadShapes()]).then(([scen]) => {
      slot.innerHTML = '';
      if (!scen || !scen.available) {
        slot.append(el('p', 'cl-check', S('scenNone')));
        return;
      }
      scenCache[key] = scen;
      if (!scen.pick) scen.pick = 'ssp245';
      const draw = () => {
        slot.innerHTML = '';
        const country = (shapes || []).find((c) => c.iso === scen.country);
        slot.append(el('p', 'cl-check', S('scenNote', { months: monthNames(scen.months), country: country ? (lang() === 'de' ? country.de : country.name) : scen.country })));
        slot.append(pills(SSP_ORDER.map((k) => ({ key: k, label: `${S(k)} ${S(`${k}Name`)}`, color: SSP[k] })), scen.pick, (k) => { scen.pick = k; draw(); }));
        const grid = el('div', 'cl-scen-grid');
        grid.append(fsiChart(result, scen), scenarioTable(scen));
        slot.append(grid);
      };
      draw();
    });
    return box;
  }

  function scenarioTable(scen) {
    const wrap = el('div', 'cl-facts-wrap');
    const table = el('table', 'cl-facts cl-scen-table');
    const head = el('thead');
    const hr = el('tr');
    hr.append(el('th', null, S('scenTable')));
    for (const k of SSP_ORDER) {
      const th = el('th', `has-dot${k === scen.pick ? ' is-pick' : ''}`, S(k));
      th.style.setProperty('--pill', SSP[k]);
      hr.append(th);
    }
    head.append(hr);
    table.append(head);
    const body = el('tbody');
    const last = (k) => scen.scenarios[k][scen.scenarios[k].length - 1];
    const rows = [
      [S('scenWarm'), (r) => kelvin(r.warming_k.median, true)],
      [S('scenIndex', { index: indexName() }), (r) => num(r.fsi.median)],
    ];
    const any = (f) => SSP_ORDER.some((k) => (last(k).facts[f] || 0) >= 0.01) || (scen.steps[0].facts[f] || 0) >= 0.01;
    if (any('hot_days')) rows.push([S('scenHot'), (r) => S('perHundred', { n: pct(r.facts.hot_days) })]);
    if (any('summer_days')) rows.push([S('scenSummer'), (r) => S('perHundred', { n: pct(r.facts.summer_days) })]);
    if (any('muggy_days')) rows.push([S('scenMuggy'), (r) => S('perHundred', { n: pct(r.facts.muggy_days) })]);
    if (any('frost_days')) rows.push([S('scenFrost'), (r) => S('perHundred', { n: pct(r.facts.frost_days) })]);
    for (const [label, cell] of rows) {
      const tr = el('tr');
      tr.append(el('td', null, label));
      for (const k of SSP_ORDER) tr.append(el('td', k === scen.pick ? 'is-pick' : null, cell(last(k))));
      body.append(tr);
    }
    table.append(body);
    wrap.append(table);
    return wrap;
  }

  /* ---------- the card ---------- */

  function placeShell(place) {
    const card = el('article', 'cl-panel cl-place');
    card.id = place.slug;
    const head = el('div', 'cl-place-head');
    const titles = el('div');
    const h = el('h3', null, place.name);
    if (place.sample) h.append(el('span', 'cl-tag', S('sample')));
    const meta = el('div', 'cl-place-meta');
    meta.append(el('span', null, `${place.city}${place.country ? `, ${place.country}` : ''}`), el('span', null, dateRange(place.start, place.end)));
    titles.append(h, meta);
    const a = el('a', 'cl-link', S('forecastLink'));
    a.href = place.href;
    head.append(titles, a);
    card.append(head);
    const body = el('div', 'cl-place-body');
    const wait = el('div', 'cl-waiting');
    wait.append(el('span', 'cl-spinner'));
    body.append(wait);
    card.append(body);
    return { card, body };
  }

  function fillPlace(place, body, result) {
    body.innerHTML = '';
    if (!result) {
      body.append(el('p', 'cl-waiting', S('failed')));
      return;
    }
    if (result.disabled) {
      body.append(el('p', 'cl-waiting', S('off')));
      return;
    }
    if (!result.available) {
      const wait = el('div', 'cl-waiting');
      wait.append(el('span', 'cl-spinner'), el('span', null, result.preparing ? S('waiting') : S('failed')));
      body.append(wait);
      return;
    }
    const stripes = stripesChart(result);
    if (stripes) body.append(stripes);
    body.append(chips(result));
    const grid = el('div', 'cl-place-grid');
    grid.append(fsiChart(result, null), factBars(result));
    body.append(grid);
    const more = el('details', 'cl-more');
    more.append(el('summary', null, S('more')));
    let filled = false;
    more.addEventListener('toggle', () => {
      if (!more.open || filled) return;
      filled = true;
      if (result.scenarios_ready) more.append(scenarioBlock(place, result));
      more.append(factsTable(result));
      for (const line of checkLines(result)) more.append(line);
    });
    body.append(more);
    // ?open=<slug> or ?open=all: a link straight to the scenarios.
    const open = new URLSearchParams(location.search).get('open');
    if (open && (open === 'all' || open === place.slug)) more.open = true;
  }

  /* ---------- method ---------- */

  function method(spans) {
    const box = el('details', 'cl-panel cl-method');
    box.append(el('summary', null, S('methodTitle')));
    box.append(el('h4', null, S('mPeriods')), el('p', null, S('mPeriodsText', spans)));
    box.append(el('h4', null, S('mDelta')));
    const list = el('ul');
    for (let n = 1; n <= 5; n += 1) list.append(el('li', null, S(`mDelta${n}`, spans)));
    box.append(list, el('h4', null, S('mScen')), el('p', null, S('mScenText')), el('h4', null, S('mLimits')));
    const limits = el('ul');
    for (let n = 1; n <= 4; n += 1) limits.append(el('li', null, S(`mLimit${n}`)));
    box.append(limits, el('h4', null, S('mSources')));
    const sources = el('ul');
    const refs = [
      ['ERA5: Hersbach et al. (2020), Q. J. R. Meteorol. Soc., Copernicus Climate Change Service', 'https://doi.org/10.1002/qj.3803'],
      ['HighResMIP: Haarsma et al. (2016), Geosci. Model Dev.', 'https://doi.org/10.5194/gmd-9-4185-2016'],
      ['Open-Meteo climate API', 'https://open-meteo.com/en/docs/climate-api'],
      ['World Bank Climate Change Knowledge Portal, CMIP6 (CC BY 4.0)', 'https://climateknowledgeportal.worldbank.org/'],
      ['IPCC AR6 WG I, chapter 11: weather and climate extremes', 'https://www.ipcc.ch/report/ar6/wg1/chapter/chapter-11/'],
      ['IPCC AR6 WG I, chapter 8: water cycle changes', 'https://www.ipcc.ch/report/ar6/wg1/chapter/chapter-8/'],
      ['IPCC AR6 Synthesis Report, Summary for Policymakers (vulnerability)', 'https://www.ipcc.ch/report/ar6/syr/'],
      ['Hawkins et al. (2020), Observed emergence of the climate change signal, Geophys. Res. Lett.', 'https://doi.org/10.1029/2019GL086259'],
      ['Warming stripes: Ed Hawkins, showyourstripes.info', 'https://showyourstripes.info/'],
      ['Equal Earth projection: Šavrič, Patterson, Jenny (2018)', 'https://doi.org/10.1080/13658816.2018.1504949'],
      ['Natural Earth country shapes (public domain)', 'https://www.naturalearthdata.com/'],
    ];
    for (const [label, href] of refs) {
      const li = el('li');
      const a = el('a', null, label);
      a.href = href;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      li.append(a);
      sources.append(li);
    }
    box.append(sources);
    return box;
  }

  /* ---------- loading ---------- */

  let generation = 0;
  const credits = ['CMIP6 scenarios and country data: World Bank Climate Change Knowledge Portal (CC BY 4.0)', 'Country shapes: Natural Earth'];

  function api(path) {
    return fetch(path, { credentials: 'same-origin' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  }

  function loadPlace(place, body, mine) {
    const q = `/api/climate?event=${encodeURIComponent(place.slug)}&lang=${lang()}&suit=${encodeURIComponent(suitToken())}`;
    return api(q).then((result) => {
      if (mine !== generation) return;
      fillPlace(place, body, result);
      jumpToHash();
      if (result && result.credits) {
        for (const line of result.credits) if (credits.indexOf(line) < 0) credits.unshift(line);
        const foot = document.getElementById('cl-credits');
        if (foot) foot.textContent = credits.join('. ');
      }
      if (result && result.preparing) setTimeout(() => { if (mine === generation) loadPlace(place, body, mine); }, 60000);
    });
  }

  function render() {
    generation += 1;
    const mine = generation;
    const main = document.getElementById('cl-main');
    if (!main) return;
    document.documentElement.lang = lang();
    document.title = `${S('eyebrow')} – Weatherfur`;
    main.innerHTML = '';
    main.append(hero(), reasons(), southSection(), ladder());
    const section = el('section', 'cl-places-wrap');
    const h = el('h2', 'cl-section-title', S('placesTitle'));
    h.id = 'cl-places';
    const note = el('p', 'cl-section-note');
    const list = el('div', 'cl-places');
    section.append(h, note, suitBar(render), list);
    const methodSlot = el('div');
    main.append(section, methodSlot);

    Promise.all([api('/api/climate'), api(`/api/scale?lang=${lang()}&suit=${encodeURIComponent(suitToken())}`)]).then(([index, scale]) => {
      if (mine !== generation) return;
      SCALE = (scale && scale.bands) || [];
      const years = (index && index.periods) || { then: [1961, 1980], now: [2006, 2025], soon: [2036, 2050] };
      const spans = { then: yearsText(years.then), now: yearsText(years.now), soon: yearsText(years.soon) };
      note.textContent = S('placesNote', spans);
      methodSlot.replaceWith(method(spans));
      if (!index) {
        list.append(el('p', 'cl-waiting', S('failed')));
        return;
      }
      if (!index.enabled) {
        list.append(el('p', 'cl-waiting', S('off')));
        return;
      }
      if (!index.places.length) {
        list.append(el('p', 'cl-waiting', S('none')));
        return;
      }
      const shells = index.places.map((place) => {
        const shell = placeShell(place);
        list.append(shell.card);
        return { place, body: shell.body };
      });
      // Two at a time: a suit nobody has asked for yet costs the server a
      // few seconds per place.
      let next = 0;
      const step = () => {
        if (mine !== generation || next >= shells.length) return null;
        const item = shells[next];
        next += 1;
        return loadPlace(item.place, item.body, mine).then(step);
      };
      step();
      step();
      jumpToHash();
    });
  }

  /* /climate#<slug> (the event page's Climate tab): keep that card in view
     while the cards above it fill in and grow, until the reader scrolls. */
  let readerMoved = false;
  for (const name of ['wheel', 'touchstart', 'keydown', 'mousedown']) {
    window.addEventListener(name, () => { readerMoved = true; }, { passive: true, once: true });
  }
  function jumpToHash() {
    if (readerMoved || !location.hash) return;
    const target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (target) target.scrollIntoView({ block: 'start' });
  }

  function markLang() {
    const box = document.getElementById('lang-switch');
    if (!box) return;
    for (const button of box.children) button.classList.toggle('active', button.dataset.lang === lang());
  }

  function start() {
    const box = document.getElementById('lang-switch');
    if (box) {
      for (const button of box.children) {
        button.addEventListener('click', () => {
          if (window.EFW_I18N) EFW_I18N.setLang(button.dataset.lang);
          markLang();
          render();
        });
      }
    }
    markLang();
    render();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
  window.FW_CLIMATE = { strings: STRINGS };
})();
