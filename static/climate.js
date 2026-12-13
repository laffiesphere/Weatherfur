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

   Clean round 2026-12-13 (the owner: "much easier, many people need to be
   educated about the risks"): the page is now a short story, see "the
   story" below; everything above it on the old page (the reasons, the
   world explorer, the ladder, every con's card, the method) lives on in
   one fold, "How we know". The climate diagram of the con's place is
   static/climdiagram.js.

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
      ladderNote: 'Weather prediction does not stop at ten days, it changes what it can say. Past two weeks the event page shows a crystal ball. That is a joke about the name, not about the science: sub-seasonal and seasonal prediction are active research, and their skill is real, only small for one place and one week. Climate is the other end: no single day, but odds that are surely moving.',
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
      wsMeasured: 'Measured', wsProjected: 'Projection, climate models', wsNow: 'Now', wsAbout: 'projection, the models\' trend about {t} (the ups and downs are illustrative)',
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

      // The story (clean round 2026-12-13): the page as four short screens.
      heroHeat: 'Con summers are getting hotter',
      heroFrost: 'Con winters are getting milder',
      heroWarm: 'Your con\'s days are getting warmer',
      leadStripes: 'Each stripe is one year of the weeks around {con} in {city}, {season}: blue cooler, red warmer.',
      keyWarm: '{t} or more', keyHot: '{t} or more', keyFrost: 'below {t}',
      gridHot: '{n} of them {t} or more',
      daysHeat: 'Days reaching {t} in the con\'s weeks: {then} in 100 back then, {now} now, about {soon} soon.',
      daysFrost: 'Nights below {t} in the con\'s weeks: {then} in 100 back then, {now} now, about {soon} soon.',
      stripeHigh: 'The average afternoon high in the con\'s weeks.',
      heroWaves: 'Heat waves have become more frequent and more intense over most land since the 1950s. Human-caused warming is the main driver.',
      heroWavesFrost: 'Milder winters come from the same warming that makes heat waves more frequent and more intense over most land.',
      yourCon: 'Your con',
      heroData: 'Measured since 1961 (ERA5), ahead from seven climate models. The ups and downs in the projection are natural-sized but made up: no one can say which future year will be warm or cool.',
      heroNumbers: 'All numbers for {con}',
      heroNext: 'What this means in a suit',
      heroWait: 'Fetching the climate of the cons.',

      yearTitle: 'The whole year at a glance',
      yearLead: 'A climate diagram of the con\'s place. Red: each month\'s average temperature. Blue: its rain. Where the red line rises above a bar, that month is dry. The shaded column is your con.',
      suitTitle: 'Heat in a suit can make you seriously ill',
      suitLead: 'A fursuit is like a thick fur coat with a hat over your face. It holds the heat in and keeps sweat from drying, and drying sweat is how your body cools down. A warm day outside or a packed hall inside can be enough.',
      suitLeadStrong: 'Heatstroke is a medical emergency. It can kill.',
      signsLabel: 'Signs', doLabel: 'What to do',
      breakTitle: 'Heat exhaustion: stop now',
      breakSigns: 'Headache, dizziness, feeling sick, cramps, heavy sweating, very thirsty or very tired.',
      breakDo: 'Get somewhere cool, like the headless lounge. Head off, drink water, cool your skin with water and a fan. You should feel better within 30 minutes.',
      strokeTitle: 'Heatstroke: call 112 or 911 now',
      strokeSigns: 'Confused or clumsy, hot skin that has stopped sweating, fast breathing, a fit, passing out. Or still unwell after 30 minutes of rest in the cool.',
      strokeDo: 'Call 112 in Europe or 911 in North America, then tell con staff or first aid. Get the suit off and cool them with water and a fan while help comes.',
      aheadTitle: 'Stay ahead of the heat',
      ahead1: 'Drink water before you feel thirsty: before, during and after suiting.',
      ahead2: 'Take a break at least every 45 minutes, head off, in the headless lounge.',
      ahead3: 'Bring a handler. They carry water, know the way to the lounge and first aid, and see signs you might miss.',
      ahead4: 'When it is hot outside, suit indoors. A fan in the head or a cooling vest helps, but it does not make a hot day safe.',
      ahead5: 'Feeling unwell? Take the head off, even in public. Your health comes first.',
      suitCare: 'Look after each other. If a friend in suit seems off, ask, and walk them to the lounge.',

      hardTitle: 'Who is hit hardest',
      hardLead: 'In degrees, the Arctic and Europe warm fastest. In what people live through, it is the other way round: where it is already hot and humid, every extra degree adds days a body cannot cool down from.',
      hardLeast: 'The people hit hardest did the least to cause it.',
      hardPeople: '3.3 to 3.6 billion people live in places highly vulnerable to climate change.',
      hardDeaths: 'From 2010 to 2020, floods, droughts and storms killed 15 times as many people in highly vulnerable regions as in the least vulnerable ones.',
      hardPeriod: '{years} on the path of today\'s policies',
      hardPairs: 'Days a year, {then} and {later}',
      mapHeatPlain: 'Extra days a year of dangerous humid heat (heat index above 35 °C) by {years}, on the path of today\'s policies',
      whyFold: 'Why the extremes grow fastest',
      mapSourcePlain: 'Country averages from the CMIP6 climate models, World Bank Climate Change Knowledge Portal.',

      nextTitle: 'What comes next is up to us',
      nextLead: 'Every bit of extra warming makes heat worse. Deep, fast and lasting cuts in emissions would slow warming noticeably within about 20 years.',
      nextChartHeat: 'Days reaching {t} around {con}',
      nextChartFrost: 'Nights below {t} around {con}',
      nextChartWarm: 'Average afternoon high around {con}',
      in100: '{n} in 100',
      nextEnd: 'It is not too late. Which of these futures we get is still open, and what is decided in this decade shapes it for a very long time.',
      nextWait: 'Working out the futures for this con (a few seconds).',

      knowTitle: 'How we know',
      knowLead: 'This page stands on public science. The main sources, each in short, with links.',
      knowNote: 'Every con\'s numbers, the world map with all scenarios, how far ahead anyone can see, and the method with its sources.',
      knowWorld: 'The world map, all scenarios',
      foldTitle: 'All the numbers and the method',
      k1Title: 'IPCC, Sixth Assessment Report',
      k1Text: 'The UN\'s climate science assessment (2021 to 2023): hundreds of scientists summing up thousands of studies, the summaries approved line by line by the world\'s governments. It is unequivocal that humans have warmed the climate. Heat waves have become more frequent and more intense, and every bit of warming makes the hazards worse.',
      k1a: 'Physical science', k1b: 'Synthesis', k1c: 'Emissions and who caused them',
      k2Title: 'Copernicus ERA5',
      k2Text: 'The weather of every hour since 1940, rebuilt from observations around the world with a weather model, by ECMWF for the EU\'s Copernicus programme. The measured stripes, then and now, and the climate diagram come from it, through Open-Meteo.',
      k2a: 'ERA5 at ECMWF', k2b: 'Open-Meteo archive',
      k3Title: 'Climate models (CMIP6)',
      k3Text: 'The world\'s climate models, run on shared scenarios. Soon (2036 to 2050) comes from seven high-resolution models (HighResMIP); the futures and the world map from the World Bank\'s CMIP6 summaries per country.',
      k3a: 'Open-Meteo climate API', k3b: 'World Bank climate portal',
      k4Title: 'Climate Action Tracker and UNEP',
      k4Text: 'Two independent checks of where today\'s policies lead: about 2.7 °C by 2100 (Climate Action Tracker, November 2026) and 2.8 °C (UNEP Emissions Gap Report 2026). The Paris Agreement aims for well below 2 °C, and for 1.5 °C.',
      k4a: 'Climate Action Tracker', k4b: 'UNEP Emissions Gap Report',
      k5Title: 'Show Your Stripes',
      k5Text: 'Ed Hawkins\' warming stripes (University of Reading): one stripe per year, blue cooler, red warmer. The stripes at the top of this page are the same idea for your con\'s weeks.',
      k5a: 'showyourstripes.info',
      k6Title: 'Heat and health',
      k6Text: 'The World Health Organization on heat and health, the NHS on the signs and the first aid of heat exhaustion and heatstroke, Anthrocon\'s guide to suiting in summer, and WikiFur on handlers.',
      k6a: 'WHO', k6b: 'NHS', k6c: 'Anthrocon', k6d: 'WikiFur',

      leastPeople: 'Share of the world\'s people', leastPeopleValue: '13 %',
      leastCo2: 'Share of all CO₂ from fossil fuels and industry since 1850', leastCo2Value: 'less than 0.4 %',
      leastWho: 'The least developed countries on the UN\'s list: 13 % of the world\'s people in 2019, less than 0.4 % of the CO₂ from 1850 to 2019.',

      scenChoose: 'Choose a future',
      name126: 'Optimistic', name245: 'Today\'s policies', name370: 'Pessimistic', name585: 'Worst case',
      about126: 'Strong, fast cuts in emissions: about 1.8 °C of global warming by 2100.',
      about245: 'Where today\'s policies lead: about 2.7 to 2.8 °C by 2100. This path ends near 2.7 °C.',
      about370: 'Cuts stall and emissions keep rising: about 3.6 °C by 2100.',
      about585: 'Emissions keep growing fast: about 4.4 °C by 2100, far above where today\'s policies lead.',
      rowNow: 'Now', row2050: 'Around 2050', row2100: 'Towards 2100',
      nextSpread: 'Towards 2100: {best} on the optimistic path, {worst} in the worst case.',

      briefTitle: 'The facts in brief',
      briefLead: 'Each one checked against the report it comes from.',
      f1Big: '11 of 11', f1: 'The last 11 years, 2015 to 2025, were the 11 warmest ever measured.',
      f2: 'Europe is about {eu} warmer than before industrial times, the world about {world}. No continent warms faster.',
      f3Big: '×4', f3: 'In Germany, days of {t30} or more are four times as common as in the 1950s, days of {t25} or more twice as common.',
      f4Big: '×2.8', f4: 'A heat extreme that used to come once in ten years now comes 2.8 times as often. At {w2} of warming it would be 5.6 times.',
      f5Big: 'No. 1', f5: 'In recent decades, heat has been the leading cause of deaths from extreme weather in Europe.',
      f6Big: '62,700', f6: 'An estimated 62,700 people died from heat in Europe in the summer of 2024.',
      f7: 'Tropical nights, when it does not cool below {t20}, have become more common in Europe since the 1980s. Hot nights give the body little rest.',
      f8Big: '16', f8: 'In 2024 the average person had 16 extra days of health-threatening heat, caused by climate change.',
      f9Big: '46 %', f9: 'Renewables made nearly half of Europe\'s electricity in 2025. The switch is well under way.',
      k7Title: 'The yearly check-ups',
      k7Text: 'The facts in brief come from the reports that take the climate\'s pulse every year: the WMO\'s State of the Global Climate, Copernicus\' European State of the Climate, the German weather service DWD, the Lancet Countdown on health and climate change, and a study of Europe\'s heat deaths in Nature Medicine.',
      k7a: 'WMO 2025', k7b: 'Copernicus, Europe 2025', k7c: 'DWD (German)', k7d: 'Lancet Countdown 2025', k7e: 'Nature Medicine',
      bigHeat: 'days in 100 reach {t} or more around {con}: today, and towards 2100 on this path. Warm in a T-shirt, hot in a fursuit.',
      bigFrost: 'nights in 100 fall below {t} around {con}: today, and towards 2100 on this path.',
      of100: 'in 100',
      dotsHeat: '{name}: {n} of 100 days reach {t} or more, {hot} of them {t30}',
      dotsFrost: '{name}: {n} of 100 nights fall below {t}',
      dotsCooler: 'cooler', dotsMilder: 'milder',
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
      ladderNote: 'Wettervorhersage hört nicht nach zehn Tagen auf, sie ändert, was sie sagen kann. Ab zwei Wochen zeigt die Eventseite eine Kristallkugel. Das ist ein Witz über den Namen, nicht über die Wissenschaft: subsaisonale und saisonale Vorhersage sind aktive Forschung, und ihr Können ist echt, nur klein für einen Ort und eine Woche. Klima ist das andere Ende: kein einzelner Tag, aber Wahrscheinlichkeiten, die sich sicher verschieben.',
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
      wsMeasured: 'Gemessen', wsProjected: 'Projektion, Klimamodelle', wsNow: 'Heute', wsAbout: 'Projektion, Trend der Modelle etwa {t} (das Auf und Ab ist nur beispielhaft)',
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

      heroHeat: 'Con-Sommer werden heißer',
      heroFrost: 'Con-Winter werden milder',
      heroWarm: 'Die Tage deiner Con werden wärmer',
      leadStripes: 'Jeder Streifen ist ein Jahr der Wochen rund um {con} in {city}, {season}: blau kühler, rot wärmer.',
      keyWarm: 'ab {t}', keyHot: 'ab {t}', keyFrost: 'unter {t}',
      gridHot: 'davon {n} ab {t}',
      daysHeat: 'Tage ab {t} in den Wochen der Con: damals {then} von 100, heute {now}, bald etwa {soon}.',
      daysFrost: 'Nächte unter {t} in den Wochen der Con: damals {then} von 100, heute {now}, bald etwa {soon}.',
      stripeHigh: 'Der mittlere Nachmittagshöchstwert in den Wochen der Con.',
      heroWaves: 'Hitzewellen sind seit den 1950er-Jahren über den meisten Landflächen häufiger und heftiger geworden. Hauptursache ist die vom Menschen verursachte Erwärmung.',
      heroWavesFrost: 'Mildere Winter kommen von derselben Erwärmung, die Hitzewellen über den meisten Landflächen häufiger und heftiger macht.',
      yourCon: 'Deine Con',
      heroData: 'Gemessen seit 1961 (ERA5), voraus aus sieben Klimamodellen. Das Auf und Ab in der Projektion ist so groß wie in echt, aber ausgedacht: Welches künftige Jahr warm oder kühl wird, kann niemand sagen.',
      heroNumbers: 'Alle Zahlen zu {con}',
      heroNext: 'Was das im Suit bedeutet',
      heroWait: 'Das Klima der Cons wird geholt.',

      yearTitle: 'Das ganze Jahr auf einen Blick',
      yearLead: 'Ein Klimadiagramm vom Ort der Con, wie aus der Schule. Rot: die mittlere Temperatur jedes Monats. Blau: der Niederschlag. Wo die rote Linie über einen Balken steigt, ist der Monat trocken. Die schattierte Spalte ist deine Con.',
      suitTitle: 'Hitze im Suit kann dich ernsthaft krank machen',
      suitLead: 'Ein Fursuit ist wie ein dicker Pelzmantel mit einer Mütze über dem Gesicht. Er hält die Wärme drin und lässt den Schweiß nicht trocknen, und trocknender Schweiß ist das, womit dein Körper sich abkühlt. Ein warmer Tag draußen oder eine volle Halle drinnen kann reichen.',
      suitLeadStrong: 'Ein Hitzschlag ist ein medizinischer Notfall. Er kann tödlich sein.',
      signsLabel: 'Anzeichen', doLabel: 'Was tun',
      breakTitle: 'Hitzeerschöpfung: sofort aufhören',
      breakSigns: 'Kopfschmerzen, Schwindel, Übelkeit, Krämpfe, starkes Schwitzen, großer Durst oder große Müdigkeit.',
      breakDo: 'Geh an einen kühlen Ort, zum Beispiel in die Headless Lounge. Kopf ab, Wasser trinken, die Haut mit Wasser und einem Ventilator kühlen. Nach 30 Minuten sollte es dir besser gehen.',
      strokeTitle: 'Hitzschlag: sofort 112 oder 911 rufen',
      strokeSigns: 'Verwirrt oder unsicher auf den Beinen, heiße Haut, die nicht mehr schwitzt, schnelle Atmung, ein Krampfanfall, Bewusstlosigkeit. Oder nach 30 Minuten Ruhe im Kühlen immer noch unwohl.',
      strokeDo: 'Ruf 112 (in Europa) oder 911 (in Nordamerika) und sag dem Con-Staff oder der Ersten Hilfe Bescheid. Zieh den Suit aus und kühle die Person mit Wasser und einem Ventilator, bis Hilfe kommt.',
      aheadTitle: 'Der Hitze zuvorkommen',
      ahead1: 'Trink Wasser, bevor du Durst hast: vor, während und nach dem Suiten.',
      ahead2: 'Mach spätestens alle 45 Minuten Pause, Kopf ab, in der Headless Lounge.',
      ahead3: 'Nimm einen Handler mit. Er trägt Wasser, kennt den Weg zur Lounge und zur Ersten Hilfe und sieht Anzeichen, die du übersiehst.',
      ahead4: 'Wenn es draußen heiß ist, suite drinnen. Ein Lüfter im Kopf oder eine Kühlweste hilft, macht einen heißen Tag aber nicht sicher.',
      ahead5: 'Fühlst du dich unwohl? Nimm den Kopf ab, auch in der Öffentlichkeit. Deine Gesundheit geht vor.',
      suitCare: 'Passt aufeinander auf. Wirkt jemand im Suit nicht fit, frag nach und bring die Person zur Lounge.',

      hardTitle: 'Wen es am härtesten trifft',
      hardLead: 'In Grad gemessen erwärmen sich die Arktis und Europa am schnellsten. Gemessen an dem, was Menschen erleben, ist es umgekehrt: wo es schon heiß und feucht ist, bringt jedes Grad mehr Tage, an denen sich ein Körper nicht mehr abkühlen kann.',
      hardLeast: 'Wer am härtesten getroffen wird, hat am wenigsten dazu beigetragen.',
      hardPeople: '3,3 bis 3,6 Milliarden Menschen leben an Orten, die durch den Klimawandel stark verwundbar sind.',
      hardDeaths: 'Von 2010 bis 2020 starben bei Überschwemmungen, Dürren und Stürmen in stark verwundbaren Regionen 15-mal so viele Menschen wie in den am wenigsten verwundbaren.',
      hardPeriod: '{years} auf dem Pfad der heutigen Politik',
      hardPairs: 'Tage im Jahr, {then} und {later}',
      mapHeatPlain: 'Zusätzliche Tage im Jahr mit gefährlicher feuchter Hitze (Hitzeindex über 35 °C) bis {years}, auf dem Pfad der heutigen Politik',
      whyFold: 'Warum die Extreme am stärksten wachsen',
      mapSourcePlain: 'Landesmittel aus den CMIP6-Klimamodellen, Climate Change Knowledge Portal der Weltbank.',

      nextTitle: 'Was kommt, liegt an uns',
      nextLead: 'Jedes Stück mehr Erwärmung macht die Hitze schlimmer. Tiefe, schnelle und dauerhafte Einsparungen bei den Emissionen würden die Erwärmung innerhalb von etwa 20 Jahren spürbar bremsen.',
      nextChartHeat: 'Tage ab {t} rund um {con}',
      nextChartFrost: 'Nächte unter {t} rund um {con}',
      nextChartWarm: 'Mittlerer Nachmittagshöchstwert rund um {con}',
      in100: '{n} von 100',
      nextEnd: 'Es ist nicht zu spät. Welche dieser Zukünfte es wird, ist noch offen, und was in diesem Jahrzehnt entschieden wird, prägt das für sehr lange Zeit.',
      nextWait: 'Die Zukünfte für diese Con werden berechnet (ein paar Sekunden).',

      knowTitle: 'Woher wir das wissen',
      knowLead: 'Diese Seite steht auf öffentlicher Wissenschaft. Die wichtigsten Quellen, jede kurz, mit Links.',
      knowNote: 'Die Zahlen jeder Con, die Weltkarte mit allen Szenarien, wie weit man vorausschauen kann, und die Methode mit ihren Quellen.',
      knowWorld: 'Die Weltkarte, alle Szenarien',
      foldTitle: 'Alle Zahlen und die Methode',
      k1Title: 'IPCC, Sechster Sachstandsbericht',
      k1Text: 'Die Bewertung der Klimaforschung durch die UN (2021 bis 2023): Hunderte Fachleute fassen Tausende Studien zusammen, die Zusammenfassungen sind Zeile für Zeile von den Regierungen der Welt verabschiedet. Es ist eindeutig, dass der Mensch das Klima erwärmt hat. Hitzewellen sind häufiger und heftiger geworden, und jedes Stück Erwärmung verschärft die Gefahren.',
      k1a: 'Naturwissenschaft', k1b: 'Synthese', k1c: 'Emissionen und wer sie verursacht',
      k2Title: 'Copernicus ERA5',
      k2Text: 'Das Wetter jeder Stunde seit 1940, aus Beobachtungen auf der ganzen Welt mit einem Wettermodell nachgebildet, vom EZMW für das Copernicus-Programm der EU. Die gemessenen Streifen, damals und heute, und das Klimadiagramm kommen daher, über Open-Meteo.',
      k2a: 'ERA5 beim EZMW', k2b: 'Open-Meteo-Archiv',
      k3Title: 'Klimamodelle (CMIP6)',
      k3Text: 'Die Klimamodelle der Welt, gerechnet mit gemeinsamen Szenarien. Bald (2036 bis 2050) kommt aus sieben hoch aufgelösten Modellen (HighResMIP); die Zukünfte und die Weltkarte aus den CMIP6-Zusammenfassungen der Weltbank je Land.',
      k3a: 'Klima-API von Open-Meteo', k3b: 'Klimaportal der Weltbank',
      k4Title: 'Climate Action Tracker und UNEP',
      k4Text: 'Zwei unabhängige Prüfungen, wohin die heutige Politik führt: etwa 2,7 °C bis 2100 (Climate Action Tracker, November 2026) und 2,8 °C (UNEP Emissions Gap Report 2026). Das Pariser Abkommen zielt auf deutlich unter 2 °C, möglichst 1,5 °C.',
      k4a: 'Climate Action Tracker', k4b: 'UNEP Emissions Gap Report',
      k5Title: 'Show Your Stripes',
      k5Text: 'Die Warming Stripes von Ed Hawkins (University of Reading): ein Streifen pro Jahr, blau kühler, rot wärmer. Die Streifen oben auf dieser Seite sind dieselbe Idee für die Wochen deiner Con.',
      k5a: 'showyourstripes.info',
      k6Title: 'Hitze und Gesundheit',
      k6Text: 'Die Weltgesundheitsorganisation zu Hitze und Gesundheit, der NHS zu den Anzeichen und der Ersten Hilfe bei Hitzeerschöpfung und Hitzschlag, der Leitfaden von Anthrocon zum Suiten im Sommer und WikiFur zu Handlern.',
      k6a: 'WHO', k6b: 'NHS', k6c: 'Anthrocon', k6d: 'WikiFur',

      leastPeople: 'Anteil an der Weltbevölkerung', leastPeopleValue: '13 %',
      leastCo2: 'Anteil am gesamten CO₂ aus fossilen Brennstoffen und Industrie seit 1850', leastCo2Value: 'weniger als 0,4 %',
      leastWho: 'Die am wenigsten entwickelten Länder nach der Liste der UN: 13 % der Weltbevölkerung 2019, weniger als 0,4 % des CO₂ von 1850 bis 2019.',

      scenChoose: 'Wähle eine Zukunft',
      name126: 'Optimistisch', name245: 'Heutige Politik', name370: 'Pessimistisch', name585: 'Schlimmster Fall',
      about126: 'Starke, schnelle Einsparungen: etwa 1,8 °C globale Erwärmung bis 2100.',
      about245: 'Wohin die heutige Politik führt: etwa 2,7 bis 2,8 °C bis 2100. Dieser Pfad endet bei etwa 2,7 °C.',
      about370: 'Die Einsparungen bleiben stecken, die Emissionen steigen weiter: etwa 3,6 °C bis 2100.',
      about585: 'Die Emissionen wachsen weiter schnell: etwa 4,4 °C bis 2100, weit über dem, wohin die heutige Politik führt.',
      rowNow: 'Heute', row2050: 'Um 2050', row2100: 'Gegen 2100',
      nextSpread: 'Gegen 2100: {best} auf dem optimistischen Pfad, {worst} im schlimmsten Fall.',

      briefTitle: 'Die Fakten in Kürze',
      briefLead: 'Jeder einzelne geprüft an dem Bericht, aus dem er stammt.',
      f1Big: '11 von 11', f1: 'Die letzten 11 Jahre, 2015 bis 2025, waren die 11 wärmsten seit Beginn der Messungen.',
      f2: 'Europa ist etwa {eu} wärmer als vor der Industrialisierung, die Welt etwa {world}. Kein Kontinent erwärmt sich schneller.',
      f3Big: '×4', f3: 'In Deutschland gibt es viermal so viele Tage ab {t30} wie in den 1950er-Jahren und doppelt so viele ab {t25}.',
      f4Big: '×2,8', f4: 'Ein Hitzeextrem, das früher einmal in zehn Jahren kam, kommt heute 2,8-mal so oft. Bei {w2} Erwärmung wären es 5,6-mal.',
      f5Big: 'Nr. 1', f5: 'Hitze war in den letzten Jahrzehnten in Europa die häufigste Todesursache unter den Wetterextremen.',
      f6Big: '62.700', f6: 'Schätzungsweise 62.700 Menschen starben im Sommer 2024 in Europa an der Hitze.',
      f7: 'Tropennächte, in denen es nicht unter {t20} abkühlt, sind in Europa seit den 1980er-Jahren häufiger geworden. Der Körper findet darin kaum Erholung.',
      f8Big: '16', f8: '2024 hatte jeder Mensch im Schnitt 16 zusätzliche Tage mit gesundheitsgefährdender Hitze, verursacht durch den Klimawandel.',
      f9Big: '46 %', f9: 'Erneuerbare lieferten 2025 fast die Hälfte von Europas Strom. Der Wandel ist in vollem Gang.',
      k7Title: 'Die jährlichen Bestandsaufnahmen',
      k7Text: 'Die Fakten in Kürze stammen aus den Berichten, die jedes Jahr den Puls des Klimas messen: State of the Global Climate der WMO, European State of the Climate von Copernicus, der Deutsche Wetterdienst, der Lancet Countdown zu Gesundheit und Klimawandel und eine Studie zu Europas Hitzetoten in Nature Medicine.',
      k7a: 'WMO 2025', k7b: 'Copernicus, Europa 2025', k7c: 'DWD', k7d: 'Lancet Countdown 2025', k7e: 'Nature Medicine',
      bigHeat: 'von 100 Tagen erreichen rund um {con} {t} oder mehr: heute, und gegen 2100 auf diesem Pfad. Warm im T-Shirt, heiß im Fursuit.',
      bigFrost: 'von 100 Nächten fallen rund um {con} unter {t}: heute, und gegen 2100 auf diesem Pfad.',
      of100: 'von 100',
      dotsHeat: '{name}: {n} von 100 Tagen erreichen {t} oder mehr, {hot} davon {t30}',
      dotsFrost: '{name}: {n} von 100 Nächten fallen unter {t}',
      dotsCooler: 'kühler', dotsMilder: 'milder',
    },
  };

  /* Where each fact on the story screens comes from: a short label after
     the sentence, linking to the source (clean round 2026-12-13). */
  const SOURCES = {
    ipccWg1: ['IPCC', 'https://www.ipcc.ch/report/ar6/wg1/chapter/summary-for-policymakers/'],
    ipccSyr: ['IPCC', 'https://www.ipcc.ch/report/ar6/syr/resources/spm-headline-statements/'],
    who: ['WHO', 'https://www.who.int/news-room/fact-sheets/detail/climate-change-heat-and-health'],
    nhs: ['NHS', 'https://www.nhs.uk/conditions/heat-exhaustion-heatstroke/'],
    cdc: ['CDC', 'https://www.cdc.gov/niosh/heat-stress/about/illnesses.html'],
    anthrocon: ['Anthrocon', 'https://www.anthrocon.org/guides/fursuiting-in-the-summer/'],
    handler: ['WikiFur', 'https://en.wikifur.com/wiki/Fursuit_handler'],
    dwd: ['DWD', 'https://www.dwd.de/DE/service/lexikon/begriffe/S/Sommertag.html'],
    ipccWg3: ['IPCC', 'https://www.ipcc.ch/report/ar6/wg3/chapter/summary-for-policymakers/'],
    cat: ['Climate Action Tracker', 'https://climateactiontracker.org/global/temperatures/'],
    unep: ['UNEP', 'https://www.unep.org/en/publication-series/emissions-gap-report'],
    wmo: ['WMO', 'https://wmo.int/publication-series/state-of-global-climate/state-of-global-climate-2025'],
    c3s: ['Copernicus', 'https://climate.copernicus.eu/esotc/2025'],
    dwd2025: ['DWD', 'https://www.dwd.de/DE/wetter/thema_des_tages/2025/9/28.html'],
    natmed: ['Nature Medicine', 'https://www.nature.com/articles/s41591-025-03954-7'],
    lancet: ['Lancet Countdown', 'https://lancetcountdown.org/2025-report/'],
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

  /** The old head (title, long lead, a ribbon of stripes). Unused since the
   *  clean round (2026-12-13): screen 1 of the story (drawHero) took its place. */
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

  /** The old "Who feels it most" panel. Unused since the clean round
   *  (2026-12-13): its words are screen 3 (hardestSection), its map and
   *  controls the explorer in the fold (worldExplorer). */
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
    Promise.all([worldData(), loadShapes()]).then(([world, countries]) => {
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

  /* A view is what the map and the pairs show: which measure, scenario and
     period. The explorer in "How we know" changes southState; the story's
     map keeps a fixed, plain one (STORY_VIEW). */
  function periodText(view) {
    const years = view.period.replace('-', ` ${to()} `);
    return view.plain ? S('hardPeriod', { years }) : `${years}, ${S(view.scenario)}`;
  }

  function worldMap(world, countries, view) {
    view = view || southState;
    const metric = view.metric;
    const steps = metric === 'heat' ? HEAT_STEPS : WARM_STEPS;
    const key = `${view.scenario}/${view.period}`;
    const wrap = el('figure', 'cl-map');
    const title = view.plain
      ? S('mapHeatPlain', { years: view.period.replace('-', ` ${to()} `) })
      : S(metric === 'heat' ? 'mapHeat' : 'mapWarm', { period: periodText(view) });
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
    caption.append(el('b', null, title), legend, el('span', 'cl-map-source', S(view.plain ? 'mapSourcePlain' : 'mapSource')));
    if (metric === 'warm') caption.append(el('span', 'cl-map-note', S('mapWarmNote')));
    wrap.append(caption);
    return wrap;
  }

  /** Then and later, per country: a dot, a bar, a dot. */
  function dumbbells(world, countries, view) {
    view = view || southState;
    const north = view.north || NORTH;
    const south = view.south || SOUTH;
    const names = {};
    for (const c of countries) names[c.iso] = lang() === 'de' ? c.de : c.name;
    // The story's short list: the long official name would be cut off on a phone.
    if (view.plain) names.USA = 'USA';
    const key = `${view.scenario}/${view.period}`;
    const rows = [];
    let top = 1;
    for (const iso of north.concat(south)) {
      const entry = world.countries[iso];
      if (!entry) continue;
      const then = entry.hi35_then || 0;
      const soon = then + Math.max(0, entry.hi35[key] || 0);
      top = Math.max(top, soon);
      rows.push({ iso, then, soon, warm: entry.warming[key], south: south.indexOf(iso) >= 0 });
    }
    const box = el('figure', `cl-dumb${view.plain ? ' is-plain' : ''}`);
    const later = view.period.replace('-', ` ${to()} `);
    box.append(el('figcaption', null, view.plain
      ? S('hardPairs', { then: `1995 ${to()} 2014`, later })
      : S('dumbHeat', { period: later, scenario: S(view.scenario) })));
    const key2 = el('p', 'cl-dumb-key');
    key2.append(el('i', 'cl-dumb-then is-key'), document.createTextNode(` 1995 ${to()} 2014  `));
    const laterDot = el('i', 'cl-dumb-soon is-key');
    laterDot.style.background = SSP[view.scenario];
    key2.append(laterDot, document.createTextNode(` ${later}  `));
    // The story keeps to days; the degrees column is for the explorer.
    if (!view.plain) key2.append(el('span', 'cl-dumb-warm', S('warmCol')));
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
        bar.style.background = SSP[view.scenario];
        const a = el('i', 'cl-dumb-then');
        a.style.left = `${(row.then / max) * 100}%`;
        const b = el('i', 'cl-dumb-soon');
        b.style.left = `${(row.soon / max) * 100}%`;
        b.style.background = SSP[view.scenario];
        track.append(bar, a, b);
        line.append(track, el('span', 'cl-dumb-value', `${Math.round(row.then)} → ${Math.round(row.soon)}`));
        if (!view.plain) {
          const warm = el('span', 'cl-dumb-warm', kelvin(row.warm, true));
          warm.title = S('warmTag', { k: kelvin(row.warm, true) });
          line.append(warm);
        }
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

  /* ---------- warming stripes (owner, 2026-12-13) ----------
     Real warming stripes, Ed Hawkins' way: one solid stripe per year, its
     colour that year's temperature over the con's weeks against 1961-1990,
     blue cooler, red warmer. The measured years run to the last full year;
     a "now" mark stands after it. The years beyond are a projection and
     are labelled so. Each projected stripe is the models' trend for that
     year, the straight line from the measured "now" (the mean of its years)
     to the models' "soon" (the mean of theirs), plus made-up year-to-year
     ups and downs as large as the con's weeks really have (owner,
     2026-12-13: a straight ramp does not look like years). The ups and
     downs are illustrative, the same on every visit, and do not move the
     trend. No hatching: the label and the mark say which part is which. */

  /** Mean of the stripes' values for the years from..to. */
  function meanOver(st, from, to) {
    const picked = st.t.filter((v, n) => st.years[n] >= from && st.years[n] <= to && v !== null);
    return picked.length ? picked.reduce((a, b) => a + b, 0) / picked.length : null;
  }

  /** How much one year of the con's weeks differs from the next by nature:
   *  the spread of the year-to-year changes over sqrt(2). The slow warming
   *  trend hardly moves from one year to the next, so the changes are
   *  nearly all natural variability, and the difference of two independent
   *  years spreads sqrt(2) times as wide as one year does. */
  function yearToYearSpread(st) {
    const steps = [];
    for (let n = 1; n < st.t.length; n += 1) {
      if (st.t[n] !== null && st.t[n - 1] !== null) steps.push(st.t[n] - st.t[n - 1]);
    }
    if (steps.length < 10) return 0;
    const mean = steps.reduce((a, b) => a + b, 0) / steps.length;
    const variance = steps.reduce((a, b) => a + (b - mean) * (b - mean), 0) / (steps.length - 1);
    return Math.sqrt(variance) / Math.SQRT2;
  }

  /** A small seeded random generator (mulberry32): the same numbers for
   *  the same con on every visit, so the projection does not flicker. */
  function seededRandom(seedText) {
    let seed = 2166136261;
    for (let n = 0; n < seedText.length; n += 1) seed = Math.imul(seed ^ seedText.charCodeAt(n), 16777619);
    return () => {
      seed = (seed + 0x6d2b79f5) | 0;
      let x = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x;
      return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
    };
  }

  /** ``count`` bell-curve wiggles with the given spread, with their own
   *  average and slope taken out, so adding them leaves the trend as it is. */
  function wiggles(count, spread, random) {
    const out = [];
    for (let n = 0; n < count; n += 1) {
      // Box-Muller: two even random numbers make one bell-curve one.
      const u = Math.max(random(), 1e-9);
      out.push(spread * Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * random()));
    }
    if (count < 3) return out.map(() => 0);
    const midIndex = (count - 1) / 2;
    const mean = out.reduce((a, b) => a + b, 0) / count;
    let num = 0;
    let den = 0;
    out.forEach((v, n) => {
      num += (n - midIndex) * (v - mean);
      den += (n - midIndex) * (n - midIndex);
    });
    const slope = num / den;
    return out.map((v, n) => v - mean - slope * (n - midIndex));
  }

  /** The projected years: the trend from the measured "now" to "soon",
   *  each year with natural-sized ups and downs. ``trend`` is kept for the
   *  tooltip, which names the trend, not the made-up year. */
  function projectedYears(st, nowYears) {
    if (st.soon === null || st.soon === undefined || !st.soon_years || !nowYears) return [];
    const nowMean = meanOver(st, nowYears[0], nowYears[1]);
    if (nowMean === null) return [];
    const nowMid = (nowYears[0] + nowYears[1]) / 2;
    const soonMid = (st.soon_years[0] + st.soon_years[1]) / 2;
    const slope = (st.soon - nowMean) / (soonMid - nowMid);
    const first = st.years[st.years.length - 1] + 1;
    const count = Math.max(0, st.soon_years[1] - first + 1);
    const random = seededRandom(`${st.years[0]}|${st.reference}|${st.soon}|${count}`);
    const wiggle = wiggles(count, yearToYearSpread(st), random);
    const out = [];
    for (let n = 0; n < count; n += 1) {
      const year = first + n;
      const trend = nowMean + slope * (year - nowMid);
      out.push({ year, trend, t: trend + wiggle[n] });
    }
    return out;
  }

  /** Hawkins' scale: the 16 colours span +-2.6 standard deviations of the
   *  reference years around their mean. */
  function stripeColour(st) {
    const base = st.t.filter((v, n) => st.years[n] >= 1961 && st.years[n] <= 1990 && v !== null);
    const pool = base.length >= 10 ? base : st.t.filter((v) => v !== null);
    const mean = pool.reduce((a, b) => a + b, 0) / pool.length;
    const sd = Math.sqrt(pool.reduce((a, b) => a + (b - mean) * (b - mean), 0) / Math.max(1, pool.length - 1)) || 1;
    const ref = st.reference === null || st.reference === undefined ? mean : st.reference;
    return (t) => {
      const z = (t - ref) / (2.6 * sd);
      return STRIPES[Math.max(0, Math.min(15, Math.floor((z + 1) * 8)))];
    };
  }

  /** The stripes with their labels: "measured" and "projection" over the
   *  two parts, the "now" mark between them, the years under them.
   *  ``big`` for the first screen, small for a con's card. */
  function stripesChart(result, big) {
    const st = result.stripes;
    if (!st || !st.years || st.years.length < 10 || st.reference === null) return null;
    const periods = byKey(result.periods);
    const future = projectedYears(st, periods.now && periods.now.years);
    const colour = stripeColour(st);
    const count = st.years.length + future.length;
    const box = el('figure', `cl-ws${big ? ' is-big' : ''}`);
    const label = S('stripesLabel', { from: st.years[0], ref: yearsText(st.reference_years || [1961, 1990]) });
    // Measured share of the width: where the "now" mark stands.
    const split = `${((st.years.length / count) * 100).toFixed(2)}%`;
    box.style.setProperty('--ws-split', split);
    const parts = el('div', 'cl-ws-parts');
    parts.append(el('span', 'is-measured', S('wsMeasured')));
    if (future.length) parts.append(el('span', 'is-projected', S('wsProjected')));
    const bars = el('div', 'cl-ws-bars');
    const svg = sv('svg', { viewBox: `0 0 ${count} 10`, preserveAspectRatio: 'none', class: 'cl-stripes-svg', role: 'img', 'aria-label': label });
    st.years.forEach((year, n) => {
      if (st.t[n] === null) return;
      svg.append(tip(sv('rect', { x: n, y: 0, width: 1.04, height: 10, fill: colour(st.t[n]) }), `${year}: ${temp(st.t[n])}`));
    });
    future.forEach((f, n) => {
      svg.append(tip(sv('rect', { x: st.years.length + n, y: 0, width: 1.04, height: 10, fill: colour(f.t) }), `${f.year}: ${S('wsAbout', { t: temp(f.trend) })}`));
    });
    bars.append(svg);
    if (future.length) {
      const mark = el('span', 'cl-ws-now');
      mark.setAttribute('aria-hidden', 'true');
      bars.append(mark);
    }
    const axis = el('div', 'cl-ws-axis');
    axis.append(el('span', 'is-first', `${st.years[0]}`));
    if (future.length) {
      axis.append(el('b', 'is-now', S('wsNow')), el('span', 'is-last', `${future[future.length - 1].year}`));
    } else {
      axis.append(el('span', 'is-last', `${st.years[st.years.length - 1]}`));
    }
    box.append(parts, bars, axis);
    box.title = label;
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

  /** A con's four futures, asked for once per con, suit and language: the
   *  story's last screen and the card's own block share the answer. */
  function scenarioData(slug) {
    const key = `${slug}|${suitToken()}|${lang()}`;
    if (!scenCache[key]) {
      scenCache[key] = api(`/api/climate?event=${encodeURIComponent(slug)}&scenarios=1&lang=${lang()}&suit=${encodeURIComponent(suitToken())}`)
        .then((scen) => {
          // A failed answer is not kept: the next ask tries again.
          if (!scen || !scen.available) delete scenCache[key];
          return scen;
        });
    }
    return scenCache[key];
  }

  function scenarioBlock(place, result) {
    const box = el('section', 'cl-scen');
    box.append(el('h4', null, S('scenTitle')));
    const slot = el('div');
    const wait = el('div', 'cl-waiting');
    wait.append(el('span', 'cl-spinner'), el('span', null, S('scenLoading')));
    slot.append(wait);
    box.append(slot);
    Promise.all([scenarioData(place.slug), loadShapes()]).then(([scen]) => {
      slot.innerHTML = '';
      if (!scen || !scen.available) {
        slot.append(el('p', 'cl-check', S('scenNone')));
        return;
      }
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
    // con-<slug>, not the bare slug: /climate#<slug> (the event page's
    // Climate link) opens the story on that con instead (storyHashSlug).
    card.id = `con-${place.slug}`;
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

  /** The method as its own fold. Unused since the clean round (2026-12-13):
   *  the method now sits open inside "How we know" (methodBlock), one fold
   *  being enough. Kept for a page that wants it folded on its own. */
  function method(spans) {
    const box = el('details', 'cl-panel cl-method');
    box.append(el('summary', null, S('methodTitle')));
    methodContent(box, spans);
    return box;
  }

  /** The method under a plain heading, for inside "How we know". */
  function methodBlock(spans) {
    const box = el('section', 'cl-method cl-know-part');
    box.append(el('h3', 'cl-know-title', S('methodTitle')));
    methodContent(box, spans);
    return box;
  }

  function methodContent(box, spans) {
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
      ['IPCC AR6 WG I, Summary for Policymakers (A.3.1: hot extremes and heatwaves)', 'https://www.ipcc.ch/report/ar6/wg1/chapter/summary-for-policymakers/'],
      ['IPCC AR6 Synthesis Report, headline statements (A.2, B.1, C.1)', 'https://www.ipcc.ch/report/ar6/syr/resources/spm-headline-statements/'],
      ['WHO: Climate change, heat and health (fact sheet)', 'https://www.who.int/news-room/fact-sheets/detail/climate-change-heat-and-health'],
      ['NHS: Heat exhaustion and heatstroke', 'https://www.nhs.uk/conditions/heat-exhaustion-heatstroke/'],
      ['CDC NIOSH: Heat-related illnesses', 'https://www.cdc.gov/niosh/heat-stress/about/illnesses.html'],
      ['Anthrocon: Fursuiting in the summer', 'https://www.anthrocon.org/guides/fursuiting-in-the-summer/'],
      ['WikiFur: Fursuit handler; Headless lounge', 'https://en.wikifur.com/wiki/Fursuit_handler'],
      ['DWD: Sommertag (25 °C) and heißer Tag (30 °C)', 'https://www.dwd.de/DE/service/lexikon/begriffe/S/Sommertag.html'],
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
  }

  /* ---------- the story (clean round 2026-12-13) ----------
     The owner: "the climate page could be much easier, many people need to
     be educated about the risks." So the page now reads in under a minute,
     one screen per point:
       1. your con's days then, now and soon (one picture),
          and under it the con's whole year as a climate diagram (the
          owner's wish the same day, static/climdiagram.js),
       2. what heat does in a suit, and what to do,
       3. who is hit hardest (the world map),
       4. what comes next is up to us (the con's four futures).
     Everything technical (each con's charts, the scenario explorer, the
     ladder, the method) waits in one fold, "How we know". */

  const story = { places: [], results: {}, slug: null, hero: null, year: null, next: null, fold: null, scenario: 'ssp245' };
  // The map on screen 3: dangerous humid heat late this century on the
  // middle road, the explorer's own default, with a few countries beside it.
  const STORY_VIEW = { metric: 'heat', scenario: 'ssp245', period: '2080-2099', plain: true, north: ['DEU', 'USA', 'JPN'], south: ['BGD', 'IND', 'NGA'] };
  // How many cons the first screen waits for before choosing one to show.
  const HERO_WAIT = 6;

  /** A short source label after a sentence, as a link. */
  function source(key) {
    const [label, href] = SOURCES[key];
    const a = el('a', 'cl-src', label);
    a.href = href;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }

  /** A sentence and the sources it rests on. */
  function fact(tag, className, text, keys) {
    const node = el(tag, className, text);
    for (const key of keys || []) node.append(document.createTextNode(' '), source(key));
    return node;
  }

  /** A threshold in the reader's unit, whole degrees: 25 °C or 77 °F. */
  function wholeTemp(c) {
    return unitF() ? `${Math.round(c * 1.8 + 32)} °F` : `${c} °C`;
  }

  /** The con's weeks, no year: "10 to 30 August". */
  function seasonText(season) {
    if (!season || !season.from || !season.to) return '';
    const loc = lang() === 'de' ? 'de-DE' : 'en-GB';
    const a = new Date(`${season.from}T12:00:00`);
    const b = new Date(`${season.to}T12:00:00`);
    const dayMonth = { day: 'numeric', month: 'long' };
    if (a.getMonth() === b.getMonth()) return `${a.toLocaleDateString(loc, { day: 'numeric' })} ${to()} ${b.toLocaleDateString(loc, dayMonth)}`;
    return `${a.toLocaleDateString(loc, dayMonth)} ${to()} ${b.toLocaleDateString(loc, dayMonth)}`;
  }

  /** What the con's story is about. A summer con: days of 25 °C and more.
   *  A winter con has none of those, so its frost nights tell the change
   *  instead. Neither: the afternoon highs, as warming stripes. */
  function storyKind(result) {
    const periods = byKey(result.periods);
    const most = (key) => Math.max(0, ...['then', 'now', 'soon'].map((k) => (periods[k] && periods[k].facts && periods[k].facts[key]) || 0));
    if (most('summer_days') >= 0.02) return 'heat';
    if (most('frost_days') >= 0.05) return 'frost';
    return 'warm';
  }

  /** Days out of a hundred, rounded. */
  const in100 = (share) => Math.round((share || 0) * 100);

  /** The legend of the futures' bars: what orange, red or blue means.
   *  Unused since 2026-12-13: the day dots have their own key (dotsKey). */
  function heroKey(kind) {
    const row = el('p', 'cl-key');
    const item = (cls, text) => {
      const span = el('span', 'cl-key-item');
      span.append(el('i', cls), document.createTextNode(text));
      row.append(span);
    };
    if (kind === 'frost') item('is-frost', S('keyFrost', { t: wholeTemp(0) }));
    else {
      item('is-warm', S('keyWarm', { t: wholeTemp(25) }));
      item('is-hot', S('keyHot', { t: wholeTemp(30) }));
    }
    return row;
  }

  /** The line under the stripes that says what the change means in days:
   *  days reaching 25 °C for a summer con, frost nights for a winter one. */
  function daysLine(result, kind) {
    const periods = byKey(result.periods);
    const share = (key, fact) => in100(periods[key] && periods[key].facts ? periods[key].facts[fact] : 0);
    if (kind === 'warm' || !periods.then || !periods.now || !periods.soon) return null;
    const fact = kind === 'frost' ? 'frost_days' : 'summer_days';
    const vars = { t: wholeTemp(kind === 'frost' ? 0 : 25), then: share('then', fact), now: share('now', fact), soon: share('soon', fact) };
    return rich('p', 'cl-days-line', S(kind === 'frost' ? 'daysFrost' : 'daysHeat'), vars);
  }

  /** The first screen's picture: the con's own warming stripes, big, with
   *  the average afternoon high under then, now and soon (settled
   *  2026-12-13, cl-hero = stripes; the hundred-day grids went). */
  function heroStripes(result, kind) {
    const box = el('div', 'cl-hero-stripes-big');
    const stripes = stripesChart(result, true);
    if (stripes) box.append(stripes);
    const periods = byKey(result.periods);
    const row = el('div', 'cl-hero-highs');
    for (const key of ['then', 'now', 'soon']) {
      const p = periods[key];
      if (!p) continue;
      const cell = el('p', `cl-high is-${key}`);
      // Name and years as two pieces, so a phone can put them on two lines.
      const when = el('span', 'cl-high-years');
      when.append(el('span', null, S(key)), el('span', null, yearsText(p.years)));
      cell.append(when, el('b', null, temp((p.facts || {}).tmax_mean)));
      row.append(cell);
    }
    // What the three numbers are, said once for all three.
    box.append(row, el('p', 'cl-high-what', S('stripeHigh')));
    const line = daysLine(result, kind);
    if (line) box.append(line);
    return box;
  }

  /** The cons to choose from: buttons for a few, a list for many. */
  function conPicker() {
    const box = el('div', 'cl-picker');
    const label = el('span', 'cl-picker-label', S('yourCon'));
    box.append(label);
    const shown = story.places;
    if (shown.length <= 6) {
      box.append(pills(shown.map((p) => ({ key: p.slug, label: p.short_name || p.name })), story.slug, pickCon, S('yourCon')));
      return box;
    }
    const select = el('select', 'cl-select');
    select.setAttribute('aria-label', S('yourCon'));
    for (const p of shown) {
      const option = el('option', null, p.short_name || p.name);
      option.value = p.slug;
      select.append(option);
    }
    select.value = story.slug;
    select.addEventListener('change', () => pickCon(select.value));
    box.append(select);
    return box;
  }

  /** Screen 1: one message, one picture. */
  function drawHero() {
    const box = story.hero;
    if (!box) return;
    box.innerHTML = '';
    const place = story.places.find((p) => p.slug === story.slug);
    const result = place && story.results[place.slug];
    if (!place || !result) {
      const wait = el('div', 'cl-waiting cl-first-wait');
      wait.append(el('span', 'cl-spinner'), el('span', null, story.failed ? S('failed') : S('heroWait')));
      box.append(wait);
      return;
    }
    if (!result.available) {
      const wait = el('div', 'cl-waiting cl-first-wait');
      wait.append(el('span', 'cl-spinner'), el('span', null, result.preparing ? S('waiting') : S('failed')));
      box.append(wait, conPicker());
      return;
    }
    const kind = storyKind(result);
    // Two parts of words around the picture: on a phone the picture sits
    // between them, right under the title; on a wide screen both parts stand
    // left of it (climate.css, .cl-first).
    const words = el('div', 'cl-first-words');
    const title = { heat: 'heroHeat', frost: 'heroFrost', warm: 'heroWarm' }[kind];
    words.append(el('h1', null, S(title)));
    const vars = { con: place.name, city: place.city, season: seasonText(result.season) };
    words.append(el('p', 'cl-first-lead', S('leadStripes', vars)));
    const rest = el('div', 'cl-first-rest');
    rest.append(fact('p', 'cl-first-waves', S(kind === 'frost' ? 'heroWavesFrost' : 'heroWaves'), ['ipccWg1']));
    rest.append(conPicker());
    const links = el('p', 'cl-first-links');
    const down = el('a', 'cl-cue', S('heroNext'));
    down.href = '#in-a-suit';
    const numbers = el('a', 'cl-quiet-link', S('heroNumbers', { con: place.short_name || place.name }));
    numbers.href = `#con-${place.slug}`;
    numbers.addEventListener('click', (event) => {
      event.preventDefault();
      openFoldAt(`con-${place.slug}`);
    });
    links.append(down, numbers);
    rest.append(links);
    const picture = el('div', 'cl-first-picture');
    picture.append(heroStripes(result, kind));
    picture.append(el('p', 'cl-first-data', S('heroData')));
    box.append(words, picture, rest);
  }

  /** The con's year as a climate diagram, beside two lines on how to read
   *  it. The diagram itself is static/climdiagram.js. */
  function yearSection() {
    const box = el('section', 'cl-sec cl-year');
    box.id = 'year';
    const words = el('div', 'cl-year-words');
    words.append(el('h2', 'cl-sec-title', S('yearTitle')), el('p', 'cl-sec-lead', S('yearLead')));
    const slot = el('div', 'cl-year-chart');
    box.append(words, slot);
    story.yearSlot = slot;
    return box;
  }

  /** Draws the diagram for the con on screen 1, once per con. */
  function drawYear() {
    const slot = story.yearSlot;
    if (!slot || !story.slug || !window.FW_CLIMDIAGRAM) return;
    if (slot.dataset.cdSlug === story.slug) return;
    FW_CLIMDIAGRAM.draw(slot, story.slug);
  }

  /** Screen 2: what heat does in a suit. Needs no data, so it is there
   *  at once. Worded directly (settled 2026-12-13, cl-risk = direct): the
   *  owner wants people to take the risk seriously. */
  function suitSection() {
    const box = el('section', 'cl-sec cl-suit');
    box.id = 'in-a-suit';
    box.append(el('h2', 'cl-sec-title', S('suitTitle')));
    box.append(fact('p', 'cl-sec-lead', S('suitLead'), ['cdc']));
    box.append(fact('p', 'cl-sec-lead cl-strong', S('suitLeadStrong'), ['who']));
    const cards = el('div', 'cl-cards');
    cards.append(
      signCard('is-break', S('breakTitle'), S('breakSigns'), S('breakDo'), ['nhs']),
      signCard('is-stroke', S('strokeTitle'), S('strokeSigns'), S('strokeDo'), ['nhs', 'who']),
      aheadCard(),
    );
    box.append(cards, el('p', 'cl-care', S('suitCare')));
    return box;
  }

  /** A card with signs and what to do about them. */
  function signCard(cls, title, signs, todo, keys) {
    const card = el('article', `cl-card ${cls}`);
    card.append(el('h3', null, title));
    card.append(el('p', 'cl-card-label', S('signsLabel')), el('p', null, signs));
    card.append(el('p', 'cl-card-label', S('doLabel')), fact('p', null, todo, keys));
    return card;
  }

  /** The habits that keep a suiter out of the two cards beside it. */
  function aheadCard() {
    const card = el('article', 'cl-card is-ahead');
    card.append(el('h3', null, S('aheadTitle')));
    const list = el('ul', 'cl-ahead');
    const lines = [['ahead1', ['anthrocon']], ['ahead2', ['anthrocon']], ['ahead3', ['handler']], ['ahead4', ['anthrocon']], ['ahead5', []]];
    for (const [key, keys] of lines) list.append(fact('li', null, S(key), keys));
    card.append(list);
    return card;
  }

  /** Screen 3: who is hit hardest. First the one sentence that matters
   *  most (the owner, 2026-12-13: make it strong), with the fact under it
   *  as two bars; then the words and the map. */
  function hardestSection() {
    const box = el('section', 'cl-sec cl-hard');
    box.id = 'hardest';
    // The statement is the section's heading: a title above it ("Who is
    // hit hardest", hardTitle, kept unused) only said the same twice.
    const top = el('div', 'cl-hard-top');
    top.append(leastBlock());
    const words = el('div', 'cl-hard-words');
    words.append(el('p', 'cl-sec-lead', S('hardLead')));
    const points = el('ul', 'cl-hard-points');
    points.append(fact('li', null, S('hardPeople'), ['ipccSyr']), fact('li', null, S('hardDeaths'), ['ipccSyr']));
    words.append(points);
    // The map, and under it a few countries' days then and later.
    const picture = el('div', 'cl-hard-map');
    const wait = el('div', 'cl-waiting');
    wait.append(el('span', 'cl-spinner'));
    picture.append(wait);
    box.append(top, words, picture);
    Promise.all([worldData(), loadShapes()]).then(([world, countries]) => {
      picture.innerHTML = '';
      if (!world || !world.available || !countries) {
        picture.append(el('p', 'cl-check', S('failed')));
        return;
      }
      const pairs = el('div', 'cl-hard-pairs');
      pairs.append(dumbbells(world, countries, STORY_VIEW));
      picture.append(worldMap(world, countries, STORY_VIEW), pairs);
    });
    return box;
  }

  /** "The people hit hardest did the least to cause it", and the fact
   *  behind it: the least developed countries' share of the world's people
   *  against their share of all CO2 since 1850 (IPCC AR6 WGIII, SPM B.3.2
   *  and chapter 2). On a 0 to 100 % axis the second bar is a sliver:
   *  that is the point. */
  function leastBlock() {
    const block = el('div', 'cl-least');
    block.append(el('h2', 'cl-least-line', S('hardLeast')));
    const bars = el('div', 'cl-least-bars');
    const row = (label, share, value, cls) => {
      const line = el('div', `cl-least-row ${cls}`);
      const track = el('span', 'cl-least-track');
      const fill = el('i');
      fill.style.width = `${share}%`;
      track.append(fill);
      line.append(el('span', 'cl-least-label', label), track, el('b', 'cl-least-value', value));
      bars.append(line);
    };
    row(S('leastPeople'), 13, S('leastPeopleValue'), 'is-people');
    row(S('leastCo2'), 0.4, S('leastCo2Value'), 'is-co2');
    block.append(bars, fact('p', 'cl-least-who', S('leastWho'), ['ipccWg3']));
    return block;
  }

  /** The scenarios in plain words first, the IPCC's name second (the
   *  owner, 2026-12-13). "Today's policies" is SSP2-4.5 because that is
   *  where today's policies lead: about 2.7 to 2.8 °C by 2100 (Climate
   *  Action Tracker 2026, UNEP 2026), and SSP2-4.5 ends near 2.7 °C (IPCC
   *  AR6 WGI, Table SPM.1). The data has no SSP1-1.9, so no "best case". */
  const FUTURES = [
    { key: 'ssp126', sources: ['ipccWg1'] },
    { key: 'ssp245', sources: ['cat', 'unep', 'ipccWg1'] },
    { key: 'ssp370', sources: ['ipccWg1'] },
    { key: 'ssp585', sources: ['ipccWg1'] },
  ];

  /** The four futures as buttons: the plain name, the IPCC's name small
   *  beside it, the scenario's colour as a dot. A press marks itself and
   *  hands the key on. */
  function futurePicker(current, onPick) {
    const box = el('div', 'cl-pills cl-futures');
    box.setAttribute('role', 'group');
    box.setAttribute('aria-label', S('scenChoose'));
    const buttons = FUTURES.map((future) => {
      const button = el('button', 'cl-pill has-dot', S(`name${future.key.slice(3)}`));
      button.type = 'button';
      button.style.setProperty('--pill', SSP[future.key]);
      button.setAttribute('aria-pressed', future.key === current ? 'true' : 'false');
      button.append(el('small', 'cl-pill-code', S(future.key)));
      button.addEventListener('click', () => {
        for (const other of buttons) other.setAttribute('aria-pressed', other === button ? 'true' : 'false');
        onPick(future.key);
      });
      box.append(button);
      return button;
    });
    return box;
  }

  /** One period's value: days out of 100 (summer con, winter con) or the
   *  average afternoon high (neither). */
  function futureValue(facts, kind) {
    if (kind === 'warm') return { main: facts.tmax_mean || 0, hot: 0 };
    if (kind === 'frost') return { main: in100(facts.frost_days), hot: 0 };
    const warm = in100(facts.summer_days);
    return { main: warm, hot: Math.min(warm, in100(facts.hot_days)) };
  }

  const futureText = (value, kind) => (kind === 'warm' ? temp(value.main) : S('in100', { n: value.main }));

  /** The three moments shown for the chosen future: now (measured, the
   *  same in every future), around 2050 and towards 2100. */
  function futureList(result, scen, key) {
    const periods = byKey(result.periods);
    const rows = scen.scenarios[key];
    const at = (period) => rows.find((r) => r.period === period) || rows[rows.length - 1];
    return [
      { name: S('rowNow'), years: yearsText(periods.now && periods.now.years), facts: (periods.now && periods.now.facts) || {}, cls: 'is-now' },
      { name: S('row2050'), years: yearsText([2040, 2059]), facts: at('2040-2059').facts, cls: 'is-later' },
      { name: S('row2100'), years: yearsText([2080, 2099]), facts: at('2080-2099').facts, cls: 'is-later' },
    ];
  }

  /** For a con with neither warm days nor frost: the average afternoon
   *  high as bars, now, around 2050, towards 2100. */
  function futureRows(result, scen, kind, key) {
    const list = futureList(result, scen, key);
    const values = list.map((row) => futureValue(row.facts, kind));
    const top = Math.max(...values.map((v) => v.main)) || 1;
    const box = el('div', 'cl-future');
    list.forEach((row, n) => {
      const line = el('div', `cl-future-row ${row.cls}`);
      const name = el('span', 'cl-future-name', row.name);
      name.append(el('small', null, row.years));
      const track = el('span', 'cl-future-track');
      const bar = el('i', 'is-warm');
      bar.style.width = `${(values[n].main / top) * 100}%`;
      track.append(bar);
      line.append(name, track, el('span', 'cl-future-value', futureText(values[n], kind)));
      box.append(line);
    });
    return box;
  }

  /* The big picture of screen 4 (owner, 2026-12-13: "much more clearly
     that the number of hot days goes up"): for now, around 2050 and
     towards 2100 a hundred dots, one per day in a hundred of the con's
     weeks, the days reaching 25 °C filled red, those reaching 30 °C
     darker. 25 °C, not 30 °C, because that is where a suit gets hot and
     where the change is big enough to see at a glance; the darker dots
     still show the 30 °C days. A winter con gets its frost nights in
     blue. The dots are built once per con; choosing a future recolours
     them, so the change shows as a change. */

  /** The three rows of a hundred dots, and a way to fill them. */
  function dayDots(kind) {
    const box = el('div', `cl-dots-rows is-${kind}`);
    const rows = ['rowNow', 'row2050', 'row2100'].map((key, n) => {
      const row = el('div', `cl-dots-row ${n ? 'is-later' : 'is-now'}`);
      const name = el('span', 'cl-dots-name', S(key));
      const years = el('small');
      name.append(years);
      const dots = el('span', 'cl-dots');
      dots.setAttribute('role', 'img');
      for (let d = 0; d < 100; d += 1) dots.append(el('i'));
      const count = el('span', 'cl-dots-count');
      const big = el('b');
      count.append(big, el('small', null, S('of100')));
      row.append(name, dots, count);
      box.append(row);
      return { name: S(key), years, dots, big };
    });
    /** Colours the dots for one future's three moments. The grid fills
     *  column by column, so the coloured dots form one block from the left. */
    const fill = (list) => {
      list.forEach((moment, n) => {
        const row = rows[n];
        const value = futureValue(moment.facts, kind);
        row.years.textContent = moment.years;
        row.big.textContent = `${value.main}`;
        Array.from(row.dots.children).forEach((dot, d) => {
          let cls = '';
          if (kind === 'frost') cls = d < value.main ? 'is-frost' : '';
          else if (d < value.hot) cls = 'is-hot';
          else if (d < value.main) cls = 'is-warm';
          dot.className = cls;
        });
        const label = kind === 'frost' ? 'dotsFrost' : 'dotsHeat';
        row.dots.setAttribute('aria-label', S(label, { name: row.name, n: value.main, hot: value.hot, t: wholeTemp(kind === 'frost' ? 0 : 25), t30: wholeTemp(30) }));
      });
    };
    return { box, fill };
  }

  /** What the colours mean, for the dots. */
  function dotsKey(kind) {
    const row = el('p', 'cl-key cl-dots-key');
    const item = (cls, text) => {
      const span = el('span', 'cl-key-item');
      span.append(el('i', cls), document.createTextNode(text));
      row.append(span);
    };
    if (kind === 'frost') {
      item('is-frost', S('keyFrost', { t: wholeTemp(0) }));
      item('', S('dotsMilder'));
    } else {
      item('is-warm', S('keyWarm', { t: wholeTemp(25) }));
      item('is-hot', S('keyHot', { t: wholeTemp(30) }));
      item('', S('dotsCooler'));
    }
    return row;
  }

  /** The headline over the dots: "23 → 43" in big type, then in words. */
  function bigLine(list, kind, con) {
    const first = futureValue(list[0].facts, kind).main;
    const last = futureValue(list[list.length - 1].facts, kind).main;
    const line = el('p', `cl-big-line is-${kind}`);
    const t = wholeTemp(kind === 'frost' ? 0 : 25);
    line.append(el('b', null, `${first} → ${last}`), el('span', null, S(kind === 'frost' ? 'bigFrost' : 'bigHeat', { t, con })));
    return line;
  }

  /** "Towards 2100" on the optimistic path and in the worst case: the
   *  spread the choice is about. */
  function futureSpread(scen, kind) {
    const last = (key) => futureValue(scen.scenarios[key][scen.scenarios[key].length - 1].facts, kind);
    return el('p', 'cl-future-spread', S('nextSpread', { best: futureText(last('ssp126'), kind), worst: futureText(last('ssp585'), kind) }));
  }

  /** Screen 4: what comes next, for the con on screen 1, in the future the
   *  reader chooses (today's policies first). */
  function drawNext() {
    const box = story.next;
    if (!box) return;
    box.innerHTML = '';
    const head = el('div', 'cl-next-head');
    head.append(el('h2', 'cl-sec-title', S('nextTitle')), fact('p', 'cl-sec-lead', S('nextLead'), ['ipccSyr']));
    const chart = el('div', 'cl-next-chart');
    box.append(head, chart, fact('p', 'cl-next-end', S('nextEnd'), ['ipccSyr']));
    const place = story.places.find((p) => p.slug === story.slug);
    const result = place && story.results[place.slug];
    if (!result || !result.available || !result.scenarios_ready) {
      if (result && result.available) chart.append(el('p', 'cl-check', S('scenNone')));
      return;
    }
    const wait = el('div', 'cl-waiting');
    wait.append(el('span', 'cl-spinner'), el('span', null, S('nextWait')));
    chart.append(wait);
    const slug = place.slug;
    scenarioData(slug).then((scen) => {
      if (story.slug !== slug || !box.contains(chart)) return;
      chart.innerHTML = '';
      if (!scen || !scen.available) {
        chart.append(el('p', 'cl-check', S('scenNone')));
        return;
      }
      const kind = storyKind(result);
      const con = place.short_name || place.name;
      let about = el('p');
      let big = el('p');
      let bars = el('div');
      const dots = kind === 'warm' ? null : dayDots(kind);
      // Everything that depends on the chosen future, redone on each pick.
      const show = (key) => {
        story.scenario = key;
        const future = FUTURES.find((f) => f.key === key);
        const list = futureList(result, scen, key);
        const nextAbout = fact('p', 'cl-future-about', S(`about${key.slice(3)}`), future.sources);
        about.replaceWith(nextAbout);
        about = nextAbout;
        if (dots) {
          const nextBig = bigLine(list, kind, con);
          big.replaceWith(nextBig);
          big = nextBig;
          dots.fill(list);
        } else {
          const nextBars = futureRows(result, scen, kind, key);
          bars.replaceWith(nextBars);
          bars = nextBars;
        }
      };
      chart.append(el('p', 'cl-choose-label', S('scenChoose')), futurePicker(story.scenario, show), about);
      if (dots) chart.append(big, dots.box, dotsKey(kind));
      else chart.append(el('h3', 'cl-next-title', S('nextChartWarm', { con })), bars);
      chart.append(futureSpread(scen, kind));
      show(story.scenario);
    });
  }

  /* The facts in brief (owner, 2026-12-13: "just throw climate facts at
     them"). Every number checked on 2026-12-13 against its source:
     WMO State of the Global Climate 2025 (2015-2025 the 11 warmest years);
     Copernicus/WMO European State of the Climate 2025 (Europe about
     +2.5 °C over land, the world +1.4 °C, five-year means; heat the leading
     cause of deaths from extreme weather; tropical nights up since the
     1980s; renewables 46.4 % of the electricity); DWD, Thema des Tages
     28 Sep 2025 (30 °C days x4, 25 °C days x2 since the 1950s); IPCC AR6
     WGI SPM, figure SPM.6 (10-year heat extreme x2.8 at +1 °C, x5.6 at
     +2 °C); Janoš et al. 2025, Nature Medicine (62,775 heat deaths, summer
     2024, 32 countries); Lancet Countdown 2025 (16 extra health-threatening
     hot days per person in 2024 owing to climate change). The big part is
     the number to remember; the hopeful one comes last, on purpose. */
  const BRIEF = [
    { key: 'f1', src: ['wmo'] },
    { key: 'f2', src: ['c3s'], big: () => warmBy(2.5) },
    { key: 'f3', src: ['dwd2025'] },
    { key: 'f4', src: ['ipccWg1'] },
    { key: 'f5', src: ['c3s'] },
    { key: 'f6', src: ['natmed'] },
    { key: 'f7', src: ['c3s'], big: () => wholeTemp(20) },
    { key: 'f8', src: ['lancet'] },
    { key: 'f9', src: ['c3s'], cls: 'is-hope' },
  ];

  /** A warming amount in the reader's unit, at most one decimal: "2.5 °C". */
  function warmBy(k) {
    const v = unitF() ? k * 1.8 : k;
    return dec(`${Number(v.toFixed(1))} °${unitF() ? 'F' : 'C'}`);
  }

  /** The facts in brief: a number to remember, one line, its source. */
  function briefSection() {
    const box = el('section', 'cl-sec cl-brief');
    box.id = 'facts';
    box.append(el('h2', 'cl-sec-title', S('briefTitle')), el('p', 'cl-sec-lead', S('briefLead')));
    const vars = { eu: warmBy(2.5), world: warmBy(1.4), t30: wholeTemp(30), t25: wholeTemp(25), t20: wholeTemp(20), w2: warmBy(2) };
    const list = el('ul', 'cl-brief-list');
    for (const item of BRIEF) {
      const li = el('li', `cl-brief-item${item.cls ? ` ${item.cls}` : ''}`);
      li.append(el('b', 'cl-brief-big', item.big ? item.big() : S(`${item.key}Big`)), fact('p', null, S(item.key, vars), item.src));
      list.append(li);
    }
    box.append(list);
    return box;
  }

  /** Choosing a con on screen 1 redraws screens 1 and 4, and remembers it
   *  in the address (#slug), so a reload or a shared link shows the same. */
  function pickCon(slug) {
    if (!slug || slug === story.slug) return;
    story.slug = slug;
    try {
      history.replaceState(null, '', `${location.pathname}${location.search}#${encodeURIComponent(slug)}`);
    } catch (error) {
      /* a page in a frame may not touch the address: the choice still shows */
    }
    drawHero();
    drawYear();
    drawNext();
  }

  /** The con named in the address: /climate#<slug> from the event page. */
  function storyHashSlug() {
    const hash = decodeURIComponent(location.hash.slice(1));
    return story.places.some((p) => p.slug === hash) ? hash : null;
  }

  /** The con the story opens with, once enough have arrived: the one in
   *  the address, else the one with the most warm days now, because the
   *  story is about heat. Called every time a con's numbers come in. */
  function storyGot(slug) {
    if (story.slug) {
      if (slug === story.slug) {
        drawHero();
        drawNext();
      }
      return;
    }
    const wanted = storyHashSlug();
    if (wanted) {
      if (story.results[wanted]) pickCon(wanted);
      return;
    }
    const arrived = story.places.filter((p) => p.slug in story.results);
    if (arrived.length < Math.min(HERO_WAIT, story.places.length)) return;
    const ready = arrived.filter((p) => story.results[p.slug] && story.results[p.slug].available);
    if (!ready.length) {
      story.failed = arrived.length === story.places.length;
      drawHero();
      return;
    }
    const warmth = (p) => {
      const now = byKey(story.results[p.slug].periods).now;
      return now && now.facts ? (now.facts.summer_days || 0) * 100 + (now.facts.tmax_mean || 0) / 100 : 0;
    };
    const warmest = ready.reduce((best, p) => (warmth(p) > warmth(best) ? p : best), ready[0]);
    // Not through pickCon: the address keeps no slug the reader did not ask for.
    story.slug = warmest.slug;
    drawHero();
    drawYear();
    drawNext();
  }

  /** The world's numbers, asked for once: screen 3 and the explorer share them. */
  let worldAsked = null;
  function worldData() {
    if (!worldAsked) worldAsked = api('/api/climate/world').then((world) => {
      if (!world) worldAsked = null;
      return world;
    });
    return worldAsked;
  }

  /** The explorer in the fold: the map and the countries with every
   *  scenario and period to choose. */
  function worldExplorer() {
    const box = el('section', 'cl-know-part cl-south');
    box.append(el('h3', 'cl-know-title', S('knowWorld')));
    const points = el('ul', 'cl-south-points');
    points.append(el('li', null, S('southP1')), el('li', null, S('southP3')));
    box.append(points, el('p', 'cl-check', S('mapWarmNote')));
    const slot = el('div', 'cl-south-body');
    const wait = el('div', 'cl-waiting');
    wait.append(el('span', 'cl-spinner'));
    slot.append(wait);
    box.append(slot);
    Promise.all([worldData(), loadShapes()]).then(([world, countries]) => {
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

  /* "How we know" (the owner, 2026-12-13): a readable section first, the
     main sources each in two or three sentences with their links, then the
     one fold with every number and the method. */
  const KNOWN = [
    { key: 'k1', links: [['k1a', 'https://www.ipcc.ch/report/ar6/wg1/chapter/summary-for-policymakers/'], ['k1b', 'https://www.ipcc.ch/report/ar6/syr/resources/spm-headline-statements/'], ['k1c', 'https://www.ipcc.ch/report/ar6/wg3/chapter/summary-for-policymakers/']] },
    { key: 'k2', links: [['k2a', 'https://www.ecmwf.int/en/forecasts/dataset/ecmwf-reanalysis-v5'], ['k2b', 'https://open-meteo.com/en/docs/historical-weather-api']] },
    { key: 'k3', links: [['k3a', 'https://open-meteo.com/en/docs/climate-api'], ['k3b', 'https://climateknowledgeportal.worldbank.org/']] },
    { key: 'k4', links: [['k4a', 'https://climateactiontracker.org/global/temperatures/'], ['k4b', 'https://www.unep.org/en/publication-series/emissions-gap-report']] },
    { key: 'k5', links: [['k5a', 'https://showyourstripes.info/']] },
    { key: 'k7', links: [['k7a', 'https://wmo.int/publication-series/state-of-global-climate/state-of-global-climate-2025'], ['k7b', 'https://climate.copernicus.eu/esotc/2025'], ['k7c', 'https://www.dwd.de/DE/wetter/thema_des_tages/2025/9/28.html'], ['k7d', 'https://lancetcountdown.org/2025-report/'], ['k7e', 'https://www.nature.com/articles/s41591-025-03954-7']] },
    { key: 'k6', links: [['k6a', 'https://www.who.int/news-room/fact-sheets/detail/climate-change-heat-and-health'], ['k6b', 'https://www.nhs.uk/conditions/heat-exhaustion-heatstroke/'], ['k6c', 'https://www.anthrocon.org/guides/fursuiting-in-the-summer/'], ['k6d', 'https://en.wikifur.com/wiki/Fursuit_handler']] },
  ];

  /** An outside link: a new tab, no access back to this page. */
  function outLink(text, href) {
    const a = el('a', null, text);
    a.href = href;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }

  /** The sources in brief, as cards. */
  function knownCards() {
    const grid = el('div', 'cl-known');
    for (const item of KNOWN) {
      const card = el('article', 'cl-known-card');
      card.append(el('h3', null, S(`${item.key}Title`)), el('p', null, S(`${item.key}Text`)));
      const links = el('p', 'cl-known-links');
      for (const [label, href] of item.links) links.append(outLink(S(label), href));
      card.append(links);
      grid.append(card);
    }
    return grid;
  }

  /** "How we know": the sources in brief, then the one fold with every
   *  con's numbers, the world explorer, the ladder and the method. */
  function howWeKnow(onSuit) {
    const section = el('section', 'cl-sec cl-know-sec');
    section.id = 'how-we-know';
    section.append(el('h2', 'cl-sec-title', S('knowTitle')), el('p', 'cl-sec-lead', S('knowLead')), knownCards());
    const box = el('details', 'cl-know');
    box.id = 'how-we-know-more';
    const summary = el('summary');
    summary.append(el('span', 'cl-know-head', S('foldTitle')), el('span', 'cl-know-note', S('knowNote')));
    box.append(summary);
    const body = el('div', 'cl-know-body');
    const places = el('section', 'cl-know-part cl-places-wrap');
    const placesTitle = el('h3', 'cl-know-title', S('placesTitle'));
    const note = el('p', 'cl-section-note');
    const list = el('div', 'cl-places');
    places.append(placesTitle, note, suitBar(onSuit), list);
    const why = reasons();
    why.classList.add('cl-know-part');
    // Inside the fold the cards answer a narrower question than on the old page.
    why.querySelector('.cl-section-title').textContent = S('whyFold');
    const ahead = ladder();
    ahead.classList.add('cl-know-part');
    const methodSlot = el('div');
    body.append(places, why, worldExplorer(), ahead, methodSlot);
    box.append(body);
    section.append(box);
    return { box, section, note, list, methodSlot };
  }

  /** Opens the fold and brings one of its parts (a con's card) into view. */
  function openFoldAt(id) {
    if (story.fold) story.fold.open = true;
    const target = document.getElementById(id);
    if (target) target.scrollIntoView({ block: 'start', behavior: 'smooth' });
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
      // The story reads the same numbers: no second request.
      story.results[place.slug] = result;
      storyGot(place.slug);
      jumpToHash();
      if (result && result.credits) {
        for (const line of result.credits) if (credits.indexOf(line) < 0) credits.unshift(line);
        const foot = document.getElementById('cl-credits');
        if (foot) foot.textContent = credits.join('. ');
      }
      if (result && result.preparing) setTimeout(() => { if (mine === generation) loadPlace(place, body, mine); }, 60000);
    });
  }

  /** The cons in the order they are fetched: the one in the address first,
   *  so the first screen does not wait for the others. */
  function fetchOrder(places) {
    const wanted = decodeURIComponent(location.hash.slice(1)).replace(/^con-/, '');
    const first = places.filter((p) => p.slug === wanted);
    return first.concat(places.filter((p) => p.slug !== wanted));
  }

  function render() {
    generation += 1;
    const mine = generation;
    const main = document.getElementById('cl-main');
    if (!main) return;
    document.documentElement.lang = lang();
    document.title = `${S('eyebrow')} – Weatherfur`;
    main.innerHTML = '';
    main.classList.add('is-story');
    story.places = [];
    story.results = {};
    story.slug = null;
    story.failed = false;
    // Screen 1 and 4 fill in when the cons' numbers arrive (storyGot);
    // screens 2 and 3 need nothing from them.
    story.hero = el('section', 'cl-first');
    story.hero.id = 'top';
    story.next = el('section', 'cl-sec cl-next');
    story.next.id = 'next';
    const know = howWeKnow(render);
    story.fold = know.box;
    // An old link straight to a con's scenarios (?open=) or to the fold.
    if (new URLSearchParams(location.search).get('open') || /^#(how-we-know-more|con-)/.test(location.hash)) know.box.open = true;
    const year = window.FW_CLIMDIAGRAM ? yearSection() : el('div');
    main.append(story.hero, year, briefSection(), suitSection(), hardestSection(), story.next, know.section);
    drawHero();

    Promise.all([api('/api/climate'), api(`/api/scale?lang=${lang()}&suit=${encodeURIComponent(suitToken())}`)]).then(([index, scale]) => {
      if (mine !== generation) return;
      SCALE = (scale && scale.bands) || [];
      const years = (index && index.periods) || { then: [1961, 1980], now: [2006, 2025], soon: [2036, 2050] };
      const spans = { then: yearsText(years.then), now: yearsText(years.now), soon: yearsText(years.soon) };
      know.note.textContent = S('placesNote', spans);
      know.methodSlot.replaceWith(methodBlock(spans));
      const list = know.list;
      let problem = null;
      if (!index) problem = 'failed';
      else if (!index.enabled) problem = 'off';
      else if (!index.places.length) problem = 'none';
      if (problem) {
        list.append(el('p', 'cl-waiting', S(problem)));
        story.hero.innerHTML = '';
        story.hero.append(el('p', 'cl-waiting cl-first-wait', S(problem)));
        story.next.hidden = true;
        return;
      }
      story.places = index.places;
      const shells = fetchOrder(index.places).map((place) => {
        const shell = placeShell(place);
        return { place, body: shell.body, card: shell.card };
      });
      // The cards keep the index's order (by date); only the fetching starts
      // with the con in the address.
      for (const place of index.places) list.append(shells.find((s) => s.place === place).card);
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

  /* /climate#<section> or #con-<slug>: keep that part in view while the
     parts above it fill in and grow, until the reader scrolls. A bare
     #<slug> (the event page's Climate link) is the con on screen 1, at the
     top, so nothing to scroll to. */
  let readerMoved = false;
  for (const name of ['wheel', 'touchstart', 'keydown', 'mousedown']) {
    window.addEventListener(name, () => { readerMoved = true; }, { passive: true, once: true });
  }
  function jumpToHash() {
    if (readerMoved || !location.hash || storyHashSlug()) return;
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
