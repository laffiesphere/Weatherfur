/* Frontend strings and user preferences (language, temperature unit).
   Static markup carries data-i18n="key"; dynamic text calls T('key'). */

window.EFW_I18N = (function () {
  const STRINGS = {
    en: {
      'app.heading': '{event} weather',
      'app.headingPlain': 'Weatherfur',
      'app.offline': 'Offline',

      'nav.home': 'Forecast',
      'nav.radar': 'Rain radar',
      'nav.maps': 'Model maps',
      'nav.crystal': 'Crystal ball',
      'nav.display': 'Info kiosk',
      'nav.climate': 'Climate',
      'ev.menu': 'This event',
      'ev.allergies': 'Allergies',
      'allergy.title': 'Pollen allergies',
      'allergy.intro': 'Tick what you react to. Days with it in the air score lower.',
      'allergy.noData': 'no pollen data here',
      'allergy.noDataLong': 'There is no open pollen forecast for this place, so the scores are the weather alone.',
      'allergy.source.dwd': 'Pollen forecast: DWD ICON-ART (daily mean).',
      'allergy.source.cams': 'Pollen forecast: CAMS Europe, Copernicus (daily mean).',
      'allergy.day': 'Pollen: {what}',
      'nav.api': 'API',
      'app.error': 'Could not load weather data',
      'app.retry': 'Retrying shortly…',
      /* Three different reasons the page is not live, kept apart on purpose --
         see the subtitle block in app.js. */
      'app.offlineCopy':
        'Unable to fetch services. Last update: {when}.',
      'app.sourceDown':
        'DWD services can\'t be reached right now. Please stay patient!',
      'app.stale': 'Not refreshed since {when}. The conditions may have moved on.',

      /* Says a crowd is here, never what the site runs on -- it is EF's server now. */
      'load.busy': 'Higher traffic than usual. Please stay patient.',
      'load.crowded':
        'Very high traffic on the site. Site might load longer. Please be patient!',

      'fsi.heading': 'Fursuiting Index',
      'fsi.measuredAt': 'Measured {time}',
      'fsi.forecastFor': 'Forecast for {time}',
      'fsi.backToNow': 'Back to now',
      'fsi.breakdown': 'What goes into it',
      'fsi.forecastHeading': 'Forecast, next 24 hours',
      'fsi.tapHint': 'Tap a bar to see that hour in the index above.',
      'fsi.scoreHeader': 'Score',
      'fsi.costs': 'Points lost',
      'fsi.costsNone': 'none',
      'fsi.decidesAlone': 'decides alone',
      'fsi.costsMore': '+{n} more',
      'parts.title': 'What set each hour',
      'parts.ringed': 'Ringed: cost the most points',
      'parts.costsMost': 'costs most in {n} h',
      'chart.temperature': 'Temperature',
      'fsi.explainSummary': 'How is this calculated?',
      'fsi.explainBody':
        'The Index ranks the ability to be in a fursuit outdoors, from 0 to 10. It weighs heat stress from the wet-bulb temperature plus sun load, as well as temperature and wind and forecasted rain. Wet-bulb is the temperature your body can get cool down by sweating, so it reads lower than the air temperature. And the closer the two are, the less sweating helps. Dew point is a separate figure and says how clammy the air feels: Usually above 15 °C is uncomfortable. Official warnings don\'t change the score, leaving you to judge.',
      'fsi.weightsHeading': 'How much each part counts',
      'fsi.weightsNote':
        'Beyond the weighting, heat and rain are also ceilings: the Index is never better than the temperature or rain score below it, so neither of the two can be averaged away by a good day otherwise.',
      'fsi.weightsAlt': 'Share of the score carried by each part: {parts}.',

      'band.excellent': 'Excellent',
      'band.good': 'Good',
      'band.fair': 'Okay',
      'band.poor': 'Bad',
      'band.bad': 'Critical',

      'now.heading': 'Right now',
      'now.measuredAt': 'Measured at {time} by the {station} weather station',
      'now.measuredAtNoStation': 'Measured at {time}',
      'now.forecastAt': 'No station report right now, so this is the forecast for {time}',
      'now.conditions': 'Conditions',
      'venue.measuredAt': 'Our own sensor at {place}, {time}',
      'now.temperature': 'Temperature',
      'now.wetbulb': 'Wet-bulb',
      'now.dewpoint': 'Dew point',
      'now.humidity': 'Humidity',
      'now.wind': 'Wind',
      'now.gusts': 'Gusts',
      'now.rain1h': 'Rain, 1 h',
      'now.chance': '{p} % chance',
      'now.pressure': 'Pressure',
      'now.wetbulbSub': 'How well sweating still cools',
      'now.gustsTo': 'Gusts {value}',
      'now.cloudCover': 'Cloud cover {value} %',
      'now.dewDry': 'Dry air',
      'now.dewOk': 'Comfortable',
      'now.dewSticky': 'Getting clammy',
      'now.dewMuggy': 'Muggy',

      'info.about': 'What does {term} mean?',
      'info.wetbulb':
        'Wet-bulb temperature is the coolest your body can get by sweating. It is always lower than the air temperature, but the closer the two numbers are, the less sweating still helps you, and that is the part a fursuit has to cope with.',
      'info.dewpoint':
        'Dew point says how much moisture the air is carrying. Below about 12 °C the air feels dry, from around 15 °C it starts to feel uncomfortable.',

      'hour.rain': 'Rain (this hour)',
      'hour.rainChance': 'Chance of rain',
      'hour.close': 'Close',
      'hour.past': 'This hour has already passed.',

      'days.heading': 'Next days',
      'days.good': 'Good for suiting',
      'days.goodAllDay': 'Good for suiting all day',
      'days.noGood': 'No good suiting hours',
      'days.avoid': 'Avoid',
      'days.average': 'Daytime average',
      'days.partial': 'Only {n} h of forecast available.',
      'days.noData': 'No data',
      'days.tapHint': 'Open a day for its hours.',
      'days.today': 'Today',
      'days.sun': 'Sunshine',
      'days.tomorrow': 'Tomorrow',
      'days.pillLabel': 'Fursuiting Index through {day}, hour by hour',
      'days.scaleLabel': 'Temperature',

      'warnings.more': '+{n} more',
      'warnings.advance': 'ADVANCE NOTICE',
      'warnings.advanceNote': 'Advance notice: possible severe weather, not yet a warning in force.',
      'warnings.noHazard': 'Official, but no danger to anyone in a suit.',
      'warnings.noDanger': 'No danger',
      'warnings.advanceShort': 'Advance notice',
      'sev.minor': 'Minor',
      'sev.moderate': 'Moderate',
      'sev.severe': 'Severe',
      'sev.extreme': 'Extreme',
      'radar.heading': 'Rain radar',
      'radar.showWarnings': 'Show warning areas',
      'radar.updated': 'Updated {time}',
      'radar.offline': 'Unable to load fetch Radar at this moment.',
      'radar.source': 'Which radar',
      'radar.src.dwd': 'DWD Germany',
      'radar.src.opera': 'OPERA Europe',
      'radar.src.mrms': 'NOAA USA',
      'radar.scan': 'Scan of {time}',
      'radar.unavailable': 'The radar cannot be reached right now.',
      'radar.none': 'No rain radar covers this place yet.',
      'radar.lowSpec': 'The rain radar is off on this site, to save data. The lightning still shows.',
      'radar.light': 'light',
      'radar.lightning': 'Lightning',
      'radar.lightningNote': 'Lightning in the {minutes} minutes until {time}. Positions can be a few km off.',
      'radar.lightningFailed': 'Lightning cannot be loaded right now.',
      'radar.heavy': 'heavy',
      'map.twoFinger': 'Use two fingers to move the map.',
      'map.sources': 'Sources',
      'map.allCredits': 'All attributions',
      'attr.title': 'Attributions',
      'attr.tagline': 'Whose data, maps and code we use, with licences.',
      'attr.intro':
        'Built on open data. The score is ours; none of these services vouch for it.',
      'attr.loading': 'Loading the list…',
      'attr.failed': 'The list could not be loaded. Try again in a moment.',

      'model.heading': 'Model maps',
      'model.validFor': 'Run {run}, showing {valid}',
      'model.clouds': 'Total cloud amount',
      'model.temperature': '2 m temperature',
      'model.wind': '10 m wind',
      'model.unavailable': 'Model layer unavailable right now.',
      'model.run': 'Model run',
      'model.step': 'Forecast hour',
      'model.now': 'now',
      'model.hoursAhead': '{n} h after the model run',
      'model.play': 'Play the forecast hours',
      'model.pause': 'Pause',
      'model.speed': 'Playback speed {n}× (click to change)',
      'model.stepFailed': 'did not load, click to try again',
      'model.rain': 'Precipitation',
      'model.windNote': 'Arrows point the way the wind blows.',
      'model.pollen': 'Pollen',
      'model.daysAhead': '{n} days after the model run',
      'model.today': 'today',
      'model.stepDay': 'Forecast day',
      'model.gusts': '10 m gusts',
      'model.pressure': 'MSL pressure',
      'model.humidity': '2 m relative humidity',
      'model.cape': 'CAPE',
      'model.snow': 'Snowfall',
      'model.feels': 'Apparent temperature',
      'model.dewpoint': '2 m dew point',
      'model.sun': 'Global radiation',
      'model.fog': 'Visibility',
      'model.layers': 'Low, mid, high cloud',
      'model.freezing': 'Freezing level',
      'model.snowdepth': 'Snow depth',
      'model.t850': '850 hPa temperature + MSLP',
      'model.upper': '500 hPa geopotential + MSLP',
      'model.jet': '300 hPa wind (jet)',
      'model.overview': 'Overview',
      'maps.what': 'Parameter',
      'maps.group.surface': 'Surface',
      'maps.group.precip': 'Clouds and precipitation',
      'maps.group.upper': 'Upper air',
      'maps.group.convection': 'Convection',
      'maps.group.pollen': 'Pollen',
      'maps.group.overview': 'Overview',
      'maps.runValid': '{model} {run} run, valid {valid} (T+{lead})',
      'maps.layer.low': 'Low',
      'maps.layer.mid': 'Middle',
      'maps.layer.high': 'High',
      'maps.note.feels': 'How warm the air feels at 2 m with its humidity and wind, without the sun.',
      'maps.note.dewpoint': 'Dew point at 2 m. From 16 °C the air feels muggy, from 20 °C oppressive: sweat stops drying inside a suit.',
      'maps.note.sun': 'Sunlight reaching the ground, the mean of the hour before. Strong sun heats a dark suit fast.',
      'maps.note.fog': 'Visibility below 5 km. Under 1 km is fog, under 200 m dense fog.',
      'maps.note.layers': 'Low clouds white, middle grey-violet, high cirrus blue. Where they overlap, the lower one is on top.',
      'maps.note.freezing': 'Height of the 0 °C level above sea level. Snow can reach about 300 m below it.',
      'maps.note.snowdepth': 'Snow depth as the model has it.',
      'maps.note.t850': 'Colours: temperature at 850 hPa, about 1.5 km up, the air mass without the daily cycle. Lines: pressure at sea level every 4 hPa.',
      'maps.note.upper': 'Colours: height of the 500 hPa level in decametres, about 5.5 km up: troughs low and violet, ridges high and red. Lines: pressure at sea level every 4 hPa.',
      'maps.note.jet': 'Wind at 300 hPa, about 9 km up, from 100 km/h. Arrows downwind.',
      'maps.note.overview': 'Colours: temperature at 2 m in 2 °C steps. Grey-white: cloud from 3/8. Blue to red: rain, white to purple: snow, from 0.1 mm an hour. White lines: pressure at sea level every 4 hPa, H high and L low with the central pressure. Black lines: height of the 500 hPa level every 4 gpdm, about 5.5 km up.',
      'maps.readout.rain': 'rain',
      'maps.readout.snow': 'snow',
      'maps.model': 'Model',
      'maps.why.not_offered': 'not offered on this site',
      'maps.why.unavailable': 'not available right now',
      'maps.why.lacks': 'no {what} in this model',
      'maps.why.needs': 'No model here has it.',
      'maps.lines': 'Lines',
      'maps.fullscreen': 'Full screen',
      'maps.exitFullscreen': 'Leave full screen',
      'maps.notOffered': 'No maps available: ask the admin',
      'maps.lowSpec': 'The maps are off on this site, to save data',
      'maps.lowSpecTitle': 'No maps on this site',
      'maps.lowSpecText': 'This site runs lean to save data, so the model maps are off. The forecast is the same as always.',
      'maps.linesNote': 'The lines join places of the same value.',
      'maps.note.clouds': 'Cloud cover in eighths, the rain falling out of it on top.',
      'maps.note.rain': 'Rain and snow as water, per hour.',
      'maps.note.temperature': 'At 2 m above the ground. Lines every 2 degrees, labelled every 4 °C.',
      'maps.note.wind': 'Mean wind at 10 m.',
      'maps.note.gusts': 'The strongest gust of the hour at 10 m.',
      'maps.note.pressure': 'At sea level. Lines (isobars) every 2 hPa, labelled every 4; wind blows roughly along them.',
      'maps.note.humidity': 'Relative humidity at 2 m.',
      'maps.note.cape': 'The energy a rising storm cloud could draw on. High values make storms possible, not certain.',
      'maps.note.snow': 'Fresh snow, at 7 mm of snow to 1 mm of water.',
      'pollen.hazel': 'Hazel',
      'pollen.alder': 'Alder',
      'pollen.birch': 'Birch',
      'pollen.grasses': 'Grasses',
      'pollen.ragweed': 'Ragweed',
      'pollen.mugwort': 'Mugwort',
      'pollen.olive': 'Olive',
      'model.alder': 'Alder pollen',
      'model.birch': 'Birch pollen',
      'model.grasses': 'Grass pollen',
      'model.mugwort': 'Mugwort pollen',
      'model.olive': 'Olive pollen',
      'model.ragweed': 'Ragweed pollen',
      'model.hazel': 'Hazel pollen',
      'maps.pollenDaily': 'daily mean',
      'maps.empty.title': 'No maps available',
      'maps.empty.text': 'The admin of this site has not switched on any maps. Ask them if you would like some: they choose them in the admin under Maps.',
      'maps.empty.pollen': 'Pollen for Germany is still here: choose an allergen with the allergy button above.',
      'pollen.notInSeason':
        '{species} is out of season. DWD publishes it from {start} to {end}.',
      'pollen.level.low': 'Low',
      'pollen.level.moderate': 'Moderate',
      'pollen.level.high': 'High',
      'pollen.level.very_high': 'Very high',
      'pollen.source': 'ICON-ART daily mean, DWD.',
      'pollen.caveat':
        'Research data. DWD states it is not suitable for clinical use. The low/high bands are this site’s own.',

      'footer.updated': 'Updated {when}',
      'footer.mosmixRun': 'MOSMIX run {when}',
      'footer.modelRun': '{model} run {when}',
      'footer.modelRunUnconfirmed': '{model}: run not confirmed',
      'footer.viaOpenMeteo': 'via Open-Meteo',
      'footer.degraded': 'Missing right now: {sources}',
      'footer.data': 'Weather data',
      'footer.mapData': 'Map data',
      'footer.display': 'Info kiosk',
      'footer.api': 'WeatherFur API',
      'footer.disclaimer':
        'A volunteer project, not the official site of any con. Official warnings and your con’s announcements come first.',
      'footer.notifications': 'Eurofurence Notifications',
      'footer.builtBy': 'Built by',
      'footer.joinDiscord': 'Join our Discord',
      'footer.source': 'Source code',
      'footer.units': 'Units',
      'footer.rain': 'Rain',
      'footer.clock': 'Time',
      'footer.wind': 'Wind',
      'footer.privacy': 'Privacy',
      'footer.embed': 'Widget for your site',
      'footer.feedback': 'Feedback',
      'footer.sources': 'Sources of this forecast',
      'footer.attributions': 'Attributions',
      'footer.discord': 'Discord: ideas and suggestions',
      'home.runDiscord': 'Suggest something on Discord',
      'lang.label': 'Language',
      /* ---- Weatherfur: overview, suit profiles, event pages ---- */
      'site.name': 'Weatherfur',
      'site.tagline': 'Weather for furry conventions and events, in suit or out.',
      'site.intro': 'Pick what you wear, then pick your event. Every score is worked out for your suit, from a full suit to none at all.',
      'nav.events': 'All events',
      'ov.suitHeading': 'What are you wearing?',
      'ov.suitNote': 'Saved in this browser only. Every score on the site follows it.',
      'ov.spotlight': 'Partner',
      'ov.conventionsNote': 'Several days long. Forecasts open {days} days before the first day.',
      'ov.eventsNote': 'Usually a day or an evening.',
      'ov.noConventions': 'No partner conventions coming up right now.',
      'ov.noEvents': 'No events coming up right now.',
      'ov.weather': 'Weather',
      'ov.website': 'Website',
      'ov.sample': 'Sample',
      'ov.sampleNote': 'Made-up entry to show the layout',
      'ov.tbc': 'dates to be confirmed',
      'ov.via': 'on {name}',
      'ov.viaStale': 'on {name}, last read {date}',
      'ov.viaNote': 'Their own Weatherfur instance: the link opens their page',
      'ov.rainTitle': 'Chance of rain: {p}% in the wettest hour of the day',
      'ov.preview': 'Preview',
      'ov.previewNote': 'Shows the coming days at the venue. Its own forecast opens on {date}.',
      'ov.error': 'Could not load the events',
      'ov.legend': 'Index for {suit}:',
      'tier.convention': 'Convention',
      'tier.event': 'Event',
      'kind.convention': 'Convention',
      'kind.dance': 'Dance',
      'kind.furwalk': 'Furwalk',
      'kind.meet': 'Meet',
      'kind.party': 'Party',
      'kind.other': 'Event',
      'status.locked': 'Forecast opens {date}',
      'status.lockedShort': 'Opens {date}',
      'status.longrange': 'Long-range outlook: coming soon',
      'status.longrangeShort': 'Long range',
      'status.partial': 'Forecast for the first days',
      'status.forecast': 'Forecast',
      'status.live': 'Happening now',
      'status.past': 'This event is over',
      'status.dayPast': 'Over',
      'status.unavailable': 'Forecast unavailable right now',
      'role.arrival': 'Arrival',
      'role.departure': 'Departure',
      'role.day': 'Day {n}',
      'ev.daysHeading': 'During the event',
      'ev.clockPlace': 'in {place}',
      'ev.clockTitle': 'The time where the con is',
      'ev.daysNote': 'Each day scored over its daytime hours. Open a day for its hours.',
      'ev.lockedTitle': 'Too early for a forecast',
      'ev.lockedBody': 'The forecast for {event} opens {days} days before it starts, on {date}. Until then any forecast would be guesswork.',
      'ev.longrangeTitle': 'Long-range outlook',
      'ev.longrangeBody': 'These days are inside the {days}-day window, but beyond the DWD hourly forecast, which reaches about ten days ahead. A long-range outlook for them is in development.',
      'ev.pastTitle': 'This event is over',
      'ev.pastBody': 'Have a look at what is coming up next.',
      'ev.unavailableTitle': 'No forecast right now',
      'ev.unavailableBody': 'DWD could not be reached for this place. The page tries again by itself.',
      'ev.noWarnings': 'Official warnings are not available here yet.',
      'ev.restrictedTab': 'Only the national weather service forecasts here',
      'ev.restrictedTitle': 'No forecast from us here',
      'ev.restrictedBody': 'The weather law here lets only {issuer} publish forecasts. We respect that, so this page shows no forecast of its own. Their official warnings are passed on here unchanged, where this site can read them.',
      'ev.restrictedLink': 'The forecast of {issuer}',
      'warnings.elsewhere': 'We cannot show the official warnings for this place here. {issuer} has them.',
      'warnings.elsewhereLink': 'Open the official warnings',
      'maps.restricted': 'No maps here: only the national weather service forecasts',
      'maps.restrictedTitle': 'No maps for this event',
      'maps.restrictedText': 'The weather law here lets only the national weather service publish forecasts, and model maps would be one. The forecast page links to theirs.',
      'maps.rawOutput': 'Raw model output, passed on as the model gave it. It may hold large errors. For forecasts and warnings, see the Japan Meteorological Agency.',
      'warnings.issuedBy': 'Issued by {issuer}, {when}.',
      'warnings.issuedByNoTime': 'Issued by {issuer}.',
      'warnings.original': 'The original',
      'ev.liveNote': 'The event is on: here is the weather right now.',
      'ev.station': 'Forecast for DWD station {station}',
      'ev.observedAt': '"Right now" is measured at {station} ({source}, {km} km).',
      'ev.observedAtNoKm': '"Right now" is measured at {station} ({source}).',
      'ev.models': 'Forecast from {models}.',
      'ev.modelsThen': ', then ',
      'ev.probabilityFrom': 'Rain probability from {models}.',
      'ev.interpolatedFrom': 'From {when}, the hours between the model’s 3- or 6-hourly steps are interpolated by Open-Meteo.',
      'ev.links': 'Links',
      'ev.scoredFor': 'Scored for',
      'ev.change': 'Change',
      'fsi.why': 'Why this score?',
      'suit.presetsLabel': 'Suit profile',
      'suit.preset.none': 'No suit',
      'suit.preset.partial': 'Partial',
      'suit.preset.fullpartial': 'Full partial',
      'suit.preset.fullsuit': 'Fullsuit',
      'suit.preset.custom': 'Custom',
      'suit.part.head': 'Head',
      'suit.part.body': 'Body suit',
      'suit.part.handpaws': 'Hand paws',
      'suit.part.feetpaws': 'Feet paws',
      'suit.part.tail': 'Tail',
      'suit.hint': 'Tap the parts you wear, on the figure or in the list.',
      'suit.noneHint': 'Ordinary clothes: an outdoor comfort score',
      'suit.figureLabel': 'Suit parts. Tap one to switch it on or off.',
      'suit.customise': 'Customise',
      'suit.customiseDone': 'Done',
      'suit.indexSuited': 'Fursuiting Index',
      'suit.indexPlain': 'Outdoor Index',
      'tips.heading': 'Support Weatherfur',
      'tips.body': 'If it helps you, a tip towards hosting and the work is appreciated.',
      'tips.button': 'Leave a tip',
      'nav.guide': 'Description of the site',
      'ov.scoresFor': 'Scores for',
      'ov.done': 'Done',
      'ov.nextUp': 'Next up',
      'ov.happeningNow': 'Happening now',
      'ov.opensIn': 'Forecast in {n} days.',
      'ov.calendar': 'The next two weeks',
      'ov.calendarNote': 'Forecasts open {days} days ahead. Dashed days lie beyond the hourly forecast.',
      'ov.calendarEmpty': 'Nothing in the next two weeks.',
      'ov.filterAll': 'All',
      'kinds.convention': 'Conventions',
      'kinds.dance': 'Dances',
      'kinds.furwalk': 'Furwalks',
      'kinds.meet': 'Meets',
      'kinds.party': 'Parties',
      'kinds.other': 'Other',
      'ov.map': 'Where',
      'ov.guideTitle': 'New to weather?',
      'ov.guideBody': 'The weather guide explains every number on this site in plain words.',
      'ov.guide1': 'What the index means, and why it differs for your suit',
      'ov.guide2': 'What “40 % chance of rain” really says',
      'ov.guide3': 'How to stay safe in suit on a hot day',
      'ov.guideLink': 'Read the weather guide',
      'ov.partnerTitle': 'Run a con, dance or furwalk?',
      'ov.partnerBody': 'Get your event listed. It is free, and nobody pays for a place here.',
      'ov.partner1': 'A forecast page for your event, two weeks ahead',
      'ov.partner2': 'An introduction in your own words, and a link to your site',
      'ov.partner3': 'A weather widget for your own website',
      'ov.partnerLink': 'Get in touch',
      'bring.heading': 'Bring',
      'bring.cardHeading': 'What to bring',
      'bring.allDays': 'all days',
      'bring.nothing': 'Nothing special: dress for the season',
      'bring.rain': 'Umbrella or rain jacket',
      'bring.rainSuit': 'Rain coat or poncho',
      'bring.warm': 'A warm layer',
      'bring.warmSuit': 'A warm layer for breaks out of suit',
      'bring.water': 'Plenty of water',
      'bring.waterSuit': 'Water and cooling breaks',
      'bring.sun': 'Sun protection',
      'bring.sunSuit': 'Shade for breaks: fur soaks up sun',
      'bring.wind': 'Secure anything loose',
      'bring.windSuit': 'it fuckem wimdy',
      // The short form (bring.js, options.short): an icon and two words.
      'bring.nothingShort': 'Nothing special',
      'bring.short.rain': 'Umbrella',
      'bring.short.rainSuit': 'Rain cover',
      'bring.short.warm': 'Warm layer',
      'bring.short.warmSuit': 'Warm layer',
      'bring.short.water': 'Water',
      'bring.short.waterSuit': 'Water',
      'bring.short.sun': 'Sun protection',
      'bring.short.sunSuit': 'Shade',
      'bring.short.wind': 'Secure loose items',
      'bring.short.windSuit': 'it fuckem wimdy',
      'footer.howScore': 'How the score works',
      'footer.listEvent': 'List your event',
      'support.button': 'Support the project!',
      'support.short': 'Support',
      'ev.about': 'About {name}',
      'ev.previewNote': 'Preview: {event} is not on yet. This page shows the coming days in {place}, as if it started today. Its own forecast opens on {date}.',
      'guide.title': 'Description of the site',
      'home.navEvents': 'Events',
      'home.moreTitle': 'How it works, furcasters and more',
      'ev.jumpNext': 'Next 24 hours',
      'ev.jumpFirst': 'First {n} hours',
      'ev.jumpDays': 'During the event',
      'fsi.firstHoursHeading': 'First {n} hours of {event}',
      'view.label': 'View',
      /* The happiness slider (2026-12-13, feedback.js): one word per step. */
      'fb.question': 'How happy are you with this forecast?',
      'fb.hint': 'Slide to answer',
      'fb.h1': 'Very unhappy',
      'fb.h2': 'Unhappy',
      'fb.h3': 'Okay',
      'fb.h4': 'Happy',
      'fb.h5': 'Very happy',
      'fb.valuetext': '{n} of 5, {word}',
      'fb.more': 'Anything to add? (optional)',
      'fb.whatOff': 'What was off? (optional)',
      'fb.done': 'Done',
      'fb.like': 'Like',
      'fb.dislike': 'Dislike',
      'fb.thanks': 'Thank you!',
      'fb.failed': 'That did not go through. Please try again.',
      'fb.why': 'What was wrong with it?',
      'fb.send': 'Send',
      'fb.close': 'Not now',
      'view.easy': 'Simple',
      'view.full': 'Details',
      'mini.radar': 'Rain and lightning',
      'mini.maps': 'Clouds and rain',
      'mini.stations': 'Measured nearby',
      'mini.dew': 'dew {t}',
      'mini.calm': 'calm',
      'now.switch': 'Right now',
      'now.measured': 'Measured',
      'now.forecast': 'Forecast',
      'now.noStation': 'No station near here reports right now',
      'now.fell': '{mm} in the last hour',
      'info.button': 'What do the colours mean?',
      'info.title': 'Fursuiting Index (FSI)',
      'info.what': 'How comfortable and safe it is in a suit outdoors, from 0 to 10. It weighs heat, rain, wind and humid air for the outfit you picked.',
      'info.worst': 'Heat and rain can each pull it down on their own: a dry, calm hour is no good at 35 °C.',
      'easy.hours': 'Hour by hour',
      'easy.morning': 'morning',
      'easy.afternoon': 'afternoon',
      'easy.evening': 'evening',
      'easy.lowest': 'Lowest {score}',
      'easy.scoreAria': '{when}: {label}, {score} out of 10',
      'home.runGithub': 'Weatherfur on GitHub',
      'home.navHow': 'How it works',
      'home.navOrganisers': 'For organisers',
      'home.kicker': 'Weather for the furry fandom',
      'home.title': 'Be prepared for the weather',
      'home.startsIn': 'Starts in {n} days',
      'home.startsTomorrow': 'Starts tomorrow',
      'home.lead': 'One score from 0 to 10 for every furry event, in suit or out.',
      'home.factEvents': 'partner events',
      'home.factDays': 'days ahead',
      'home.factScore': 'one simple score',
      'home.factData': 'official data',
      'home.ctaEvents': 'See upcoming events',
      'home.ctaHow': 'How the score works',
      'home.free': 'Free and open source. Join us!',
      'home.trusted': 'Also used by other conventions!',
      'home.trustYourCon': 'Your convention?',
      'home.trustYourMeet': 'Your furmeet?',
      'home.trustJoin': 'Be listed here: join the project',
      'home.nowMeasured': 'Right now in {place}, measured {time}',
      'home.nowForecast': 'Right now in {place}, forecast for {time}',
      'home.rainChance': 'Rain',
      'home.next24': 'Next 24 hours',
      'home.fullForecast': 'Full forecast',
      'home.prevEvent': 'Previous event',
      'home.nextEvent': 'Next event',
      'home.howKicker': 'How it works',
      'home.howTitle': 'The weather, turned into one decision',
      'home.how1Title': 'The Fursuiting Score (FSI)',
      'home.how1Body': 'Heat, rain, wind and humidity, weighed for being outside for hours. 10 is perfect, 0 means stay in. The colour says it at a glance.',
      'home.how2Title': 'Scored for what you wear',
      'home.how2BodyEvent': 'The same weather at {event}, for three different outfits:',
      'home.how2BodyNow': 'The same weather at {event} right now, for three different outfits:',
      'home.how2BodyPlain': 'A full suit, a partial and ordinary clothes feel the same weather very differently.',
      'home.how2Note': 'Pick your own, down to single parts, on any event page.',
      'home.how3Title': 'Two weeks ahead',
      'home.how3Body': 'Every event gets its own forecast page, with each day scored and a packing list.',
      'home.how3a': '14 days',
      'home.how3aText': 'before: the event page opens',
      'home.how3b': '10 days',
      'home.how3bText': 'before: hour-by-hour forecast',
      'home.how3c': 'On the day',
      'home.how3cText': 'live conditions and warnings',
      'home.eventsTitle': 'Conventions and events',
      'ex.world': 'World',
      'ex.crumbsLabel': 'Where on the map',
      'ex.search': 'Search by name, city or country',
      'ex.searchFor': '“{q}”',
      'ex.noMatch': 'No event matches “{q}”.',
      'ex.reset': 'Back to the globe',
      'ex.sortLabel': 'Sort by',
      'ex.sortAttendance': 'Attendees',
      'ex.sortDate': 'Date, next first',
      'ex.sortName': 'Name',
      'ex.none': 'No events yet',
      'ex.yours': 'Your convention?',
      'ex.elsewhere': 'Nothing on the other continents yet.',
      'ex.oneCon': '1 convention',
      'ex.cons': '{n} conventions',
      'ex.oneEvent': '1 event',
      'ex.events': '{n} events',
      'ex.legendClimate': 'Climate (more than a month ahead)',
      'ex.legendLater': 'No hourly forecast yet',
      'ex.continent.EU': 'Europe',
      'ex.continent.NA': 'North America',
      'ex.continent.SA': 'Latin America',
      'ex.continent.AF': 'Africa',
      'ex.continent.AS': 'Asia',
      'ex.continent.OC': 'Oceania',
      /* Round 5 (2026-11-20): the front page's new parts. English only for
         now; the German ones come in a later round (ROADMAP). */
      'home.fsiReplay': 'Play again',
      'home.fsiCaptionNow': 'Right now at {event}: {score}, {label}.',
      'home.fsiCaptionPlain': 'Every part weighed, one number out.',
      'home.aheadKicker': 'A timeline of forecastability',
      'home.aheadTitle': 'How far ahead can anyone know the weather?',
      'home.aheadLead': 'This timeline explains forecastability as a whole: how much can be said about the weather at your con, from years before it to the day itself. Follow the band: the thicker it is, the more can be said.',
      'home.mythTag': 'What many think',
      'home.mythText': 'The further ahead, the less anyone knows. So if nobody can tell next month’s weather, nobody can tell the climate in 30 years.',
      'home.factTag': 'How it really is',
      'home.factText': 'Weeks ahead are the blind spot. Years ahead, the averages are known well again. Like dice: nobody can call the next throw, but out of 600 throws about 100 will be sixes.',
      'home.mythYears': 'Years before',
      'home.mythWeeks': 'Weeks',
      'home.mythDay': 'The day',
      'home.aheadGo': 'Scroll along the timeline',
      'home.aheadStageKicker': 'The timeline',
      'home.aheadStageTitle': 'From years before your con to the hour you suit up',
      'home.axisFrom': 'Years before',
      'home.axisTime': 'Time',
      'home.axisTo': 'Your con',
      'home.aheadDaysToGo': 'days to go',
      'home.aheadDayToGo': 'day to go',
      'home.aheadTheDay': 'the day',
      'home.aheadMark14': 'The event page opens, with a long-range outlook',
      'home.aheadMark10': 'Hour by hour, every day scored',
      'home.aheadMark2Title': '2 days',
      'home.aheadMark2': 'High-resolution models, refreshed every few hours',
      'home.aheadMark0': 'Live conditions, warnings and the info kiosk',
      'home.furcastKicker': 'New at the cons',
      'home.furcastTitle': 'Furcasters',
      'home.furcastLead': 'Weather volunteers at the con. Ask them on site: will it hold until the parade? Should the suit wait an hour?',
      'home.furcastSpecialty': 'Specialty',
      'home.furcastJoin': 'Become a furcaster',
      'home.furcastDiscord': 'Join our Discord',
      'home.furcastJoinNote': 'Into weather and going to a con? Help the people around you plan their day.',
      'home.mapLabel': 'Map of the events',
      'home.mapCount': '{n} events',
      'home.aheadClimateTitle': 'Climate',
      'home.aheadClimate': 'Years out: how summers at the venue have changed and where they are heading',
      'home.aheadYears': 'Years',
      'home.aheadYearsToGo': 'ahead',
      'home.hoursDemo': 'an example summer day',
      'home.aheadBeyondTitle': 'The blind spot',
      'home.aheadBeyond': 'Two weeks to a few months out: an early look, week by week, still uncertain',
      'home.furcastLeadType': 'Lead furcaster',
      'home.furcastType': 'Furcaster',
      'home.furcastRegion': 'Region',
      'home.furcastCardNo': 'No. {n}',
      'home.furcastDegree': 'Degree',
      'home.degree1': 'Hobby meteorologist',
      'home.degree2': 'Bachelor',
      'home.degree3': 'Master',
      'home.hoursTitle': 'Hour by hour',
      'home.dayIndex': 'Index',
      'home.dayRain': 'Rain',
      'home.previewDays': 'Preview: the coming days in {place}',
      'home.hoursBody': 'Every hour of every day scored, so you know when to suit up and when to take a break.',
      'home.hoursCaption': 'The next 24 hours at {event}.',
      'home.hoursParts': 'Each hour is the weighted mean of its four parts, unless heat or rain sets it alone. Ringed: the part that cost that hour the most.',
      'home.fsiMore': 'More about the score',
      'home.runKicker': 'Open source',
      'home.runTitle': 'Want forecasts for your location?',
      'home.runLead': 'Your con, furmeet or furwalk, anywhere in the world. Tell us on Discord and we put it on Weatherfur for free, or run your own copy.',
      'home.runAsk': 'Yes, add my event',
      'home.runCodeLook': 'Look at the code',
      'home.runFact1': 'Free',
      'home.runFact1Text': 'Open source (MIT), no ads, no accounts',
      'home.runFact2': 'Info kiosk',
      'home.runFact2Text': 'A live weather board for the screens at your venue',
      'home.runFact3': 'Instances and the hub',
      'home.runFact3Text': 'Run your own copy, your events still show up here',
      'home.runFact4': 'Docker',
      'home.runFact4Text': 'One container: docker compose up -d',
      'home.runStep1': 'Build the image',
      'home.runStep2': 'Set it up in your admin',
      'home.runStep3': 'Open it to your con',
      'home.runCode': 'Get the code',
      'home.runWidget': 'Or embed the widget',
      'home.runJoin': 'Join the project',
      'home.runJoinIntro': 'There are three ways in. All of them are free, and none needs an account for your attendees.',
      'home.runJoin1Title': 'Run your own',
      'home.runJoin1': 'Your con runs Weatherfur on its own machine, from one Docker container. A small server or a Raspberry Pi is enough. You set the area, the forecast models and your events in your admin page, and your furcasters post on your instance.',
      'home.runJoin2Title': 'Be on the map',
      'home.runJoin2': 'Your instance offers its events to the Weatherfur hub at weatherfur.org: tell us its address, and the hub’s admin adds it and approves each new event. The hub only reads your public event list and never writes to you. Untick “Show us in the Weatherfur hub” in your admin, and your events leave the hub at its next read.',
      'home.runJoin3Title': 'Or let us host it',
      'home.runJoin3': 'No server, no time? Send us your event’s name, dates, venue, website and logo. We put it on this site, and its forecast opens two weeks before your first day.',
      'home.runHowTitle': 'Your own instance with Docker',
      'home.runHow1': 'Get the code and build the image. Any machine with Docker works, x86 or ARM.',
      'home.runHow2': 'Make a folder for your instance, give it the compose file and its own data folder, and start it.',
      'home.runHow3': 'Open http://<your server>:8000/admin from the same network. The first visit sets the admin password. Then pick your area and models, put in your venue and add your event. The admin never answers from the internet.',
      'home.runHow4': 'Open it to your con: put a reverse proxy or a tunnel with HTTPS in front of port 8000, and link your event page from your website.',
      'home.runHowNote': 'Everything your instance keeps is in data/: back that folder up. To update, pull the code and build again; the data stays.',
      'home.runHowMore': 'The whole walk-through',
      'home.runJoinContact': 'Get in touch',
      'theme.toDay': 'Switch to day',
      'theme.toNight': 'Switch to night',
      'rail.top': 'Start',
      'rail.how': 'How it works',
      'rail.ahead': 'Timeline',
      'rail.furcasters': 'Furcasters',
      'rail.events': 'Events',
      'rail.run': 'Your con',
      'home.orgKicker': 'For organisers',
      // Round 8 (2026-11-23): the featured card's fixed slots, the events list.
      'home.fsiNow': 'FSI now',
      'home.fsiTypical': 'FSI',
      'home.factWeather': 'Weather',
      'home.factTemp': 'Temperature',
      'home.factRain': 'Precipitation',
      'home.factPressure': 'Pressure',
      'home.rainChance': '{p}% chance',
      'home.rainNext': 'this hour',
      'home.pressHigh': 'High pressure',
      'home.pressLow': 'Low pressure',
      'home.pressNormal': 'Normal',
      'home.pressRising': 'rising {d} hPa by tomorrow',
      'home.pressFalling': 'falling {d} hPa by tomorrow',
      'home.pressSteady': 'steady today',
      'home.noValue': 'no data',
      'live.day': 'Day {n} of {m}',
      'live.arrival': 'Arrival day',
      'live.departure': 'Departure day',
      'live.until': 'Until {time}',
      'live.since': 'Since {time}',
      'live.short': 'Live',
      'ev.tabOpens': 'From {date}',
      'ev.tabNoCrystal': 'Not needed',
      'ev.noCrystalBody': 'The hourly forecast covers every day of {event}: no crystal ball needed. See the Forecast tab.',
      'ev.tabSubForecast': 'Hour by hour',
      'ev.tabSubCrystal': 'Typical weeks',
      'ev.tabSubRadar': 'Live rain',
      'ev.tabSubMaps': 'ICON and more',
      'suit.outfit': 'Customise outfit',
      'tip.noForecast': 'Beyond the forecast for now.',
      'tip.range': '{lo} to {hi} over the day',
      'tip.tempRange': '{lo} to {hi}',
      'tip.rainUpTo': 'up to {p}% chance',
      'tip.gusts': 'Gusts',
      'tip.upTo': 'up to {v}',
      'tip.cloud': 'Cloud cover',
      'tip.best': 'Best hour',
    },

    de: {
      'home.aheadKicker': 'Eine Zeitleiste der Vorhersagbarkeit',
      'home.aheadTitle': 'Wie weit im Voraus lässt sich das Wetter wissen?',
      'home.aheadLead': 'Diese Zeitleiste erklärt die Vorhersagbarkeit als Ganzes: wie viel sich über das Wetter auf deiner Con sagen lässt, von Jahren vorher bis zum Tag selbst. Folge dem Band: je dicker, desto mehr lässt sich sagen.',
      'home.mythTag': 'Was viele denken',
      'home.mythText': 'Je weiter voraus, desto weniger weiß man. Wenn also niemand das Wetter im nächsten Monat kennt, kennt auch niemand das Klima in 30 Jahren.',
      'home.factTag': 'Wie es wirklich ist',
      'home.factText': 'Wochen voraus ist der blinde Fleck. Jahre voraus sind die Mittelwerte wieder gut bekannt. Wie beim Würfeln: den nächsten Wurf sagt niemand voraus, aber von 600 Würfen sind etwa 100 Sechsen.',
      'home.mythYears': 'Jahre vorher',
      'home.mythWeeks': 'Wochen',
      'home.mythDay': 'Der Tag',
      'home.aheadGo': 'Die Zeitleiste entlang scrollen',
      'home.aheadStageKicker': 'Die Zeitleiste',
      'home.aheadStageTitle': 'Von Jahren vor deiner Con bis zur Stunde, in der du in den Suit steigst',
      'home.axisFrom': 'Jahre vorher',
      'home.axisTime': 'Zeit',
      'home.axisTo': 'Deine Con',
      'home.aheadBeyondTitle': 'Der blinde Fleck',
      'home.aheadBeyond': 'Zwei Wochen bis ein paar Monate voraus: ein früher Blick, Woche für Woche, noch unsicher',
      'app.heading': 'Wetter zur {event}',
      'app.headingPlain': 'Weatherfur',
      'app.offline': 'Offline',

      'nav.home': 'Vorhersage',
      'nav.radar': 'Regenradar',
      'nav.maps': 'Modellkarten',
      'nav.crystal': 'Kristallkugel',
      'nav.display': 'Info-Kiosk',
      'nav.climate': 'Klima',
      'ev.menu': 'Dieses Event',
      'ev.allergies': 'Allergien',
      'allergy.title': 'Pollenallergien',
      'allergy.intro': 'Hake an, worauf du reagierst. Tage mit diesen Pollen in der Luft bekommen weniger Punkte.',
      'allergy.noData': 'hier keine Pollendaten',
      'allergy.noDataLong': 'Für diesen Ort gibt es keine offene Pollenvorhersage, die Werte zeigen nur das Wetter.',
      'allergy.source.dwd': 'Pollenvorhersage: DWD ICON-ART (Tagesmittel).',
      'allergy.source.cams': 'Pollenvorhersage: CAMS Europe, Copernicus (Tagesmittel).',
      'allergy.day': 'Pollen: {what}',
      'nav.api': 'API',
      'app.error': 'Wetterdaten konnten nicht geladen werden',
      'app.retry': 'Neuer Versuch in Kürze…',
      'app.offlineCopy':
        'Die Services können gerade nicht erreicht werden. Du siehst die Vorhersage von {when}.',
      'app.sourceDown':
        'Gerade sind die DWD-Services nicht erreichbar. Bitte geduldig bleiben!',
      'app.stale': 'Seit {when} nicht aktualisiert. Die Lage kann sich geändert haben.',

      'load.busy': 'Gerade sind viele Leute auf der Seite, das Laden kann etwas dauern.',
      'load.crowded':
        'Hohe Auslastung der Seite. Die Seite kann länger laden als gewohnt. Bitte bleib geduldig!',

      'fsi.heading': 'Fursuiting Index',
      'fsi.measuredAt': 'Gemessen {time}',
      'fsi.forecastFor': 'Vorhersage für {time}',
      'fsi.costs': 'Verlorene Punkte',
      'fsi.decidesAlone': 'entscheidet allein',
      'fsi.costsMore': '+{n} weitere',
      'fsi.backToNow': 'Zurück zu jetzt',
      'fsi.breakdown': 'Bestandteile',
      'fsi.forecastHeading': 'Vorhersage, nächste 24 Stunden',
      'fsi.tapHint': 'Tippe auf einen Balken, um diese Stunde oben im Index zu sehen.',
      'fsi.scoreHeader': 'Punkte',
      'fsi.explainSummary': 'Wie wird der Index berechnet?',
      'fsi.explainBody':
        'Der Index bewertet von 0 bis 10, wie angenehm und sicher es im Fursuit draußen ist. Er gewichtet die Hitzebelastung aus der Feuchtkugeltemperatur und der Sonneneinstrahlung, zusammen mit Wind und Niederschlagsvorhersage. Die Feuchtkugeltemperatur ist eine Temperatur, den dein Körper durchs Schwitzen  minimal erreichen kann. Sie liegt unter der echten Lufttemperatur, und je näher beide beieinander liegen, desto weniger bringt das Schwitzen. Der Taupunkt ist eine eigene Größe und sagt, wie schwül sich die Luft anfühlt: ab etwa 15 °C wird es klamm. Amtliche Warnungen verändern den Wert nicht: Sie sind über den betroffenen Stunden an den Balken markiert, damit du sie selbst einschätzen kannst.',
      'fsi.weightsHeading': 'Wie sehen die Gewichtungen aus?',
      'fsi.weightsNote':
        'Über die Gewichtung hinaus sind Hitze und Regen auch Obergrenzen: Der Index ist nie besser als der Wert für Temperatur oder Regen darunter, keiner von beiden lässt sich also von einem sonst guten Tag wegmitteln.',
      'fsi.weightsAlt': 'Anteil der einzelnen Faktoren am Gesamtwert: {parts}.',

      'band.excellent': 'Ausgezeichnet',
      'band.good': 'Gut',
      'band.fair': 'Okay',
      'band.poor': 'Vorsicht',
      'band.bad': 'Kritisch',

      'now.heading': 'Jetzt gerade',
      'now.measuredAt': 'Gemessen um {time} an der Wetterstation {station}',
      'now.measuredAtNoStation': 'Gemessen um {time}',
      'now.forecastAt': 'Gerade keine Stationsmeldung, daher die Vorhersage für {time}',
      'now.conditions': 'Wetterlage',
      'venue.measuredAt': 'Eigener Sensor: {place}, {time}',
      'now.temperature': 'Temperatur',
      'now.wetbulb': 'Feuchtkugel\u00ADtemperatur',
      'now.dewpoint': 'Taupunkt',
      'now.humidity': 'Luftfeuchte',
      'now.wind': 'Wind',
      'now.gusts': 'Böen',
      'now.rain1h': 'Regen, 1 h',
      'now.pressure': 'Luftdruck',
      'now.wetbulbSub': 'Wie gut Schwitzen noch kühlt',
      'now.gustsTo': 'Böen {value}',
      'now.cloudCover': 'Bewölkung {value} %',
      'now.dewDry': 'Trockene Luft',
      'now.dewOk': 'Angenehm',
      'now.dewSticky': 'Wird schwül',
      'now.dewMuggy': 'Drückend schwül',

      'info.about': 'Was bedeutet {term}?',
      'info.wetbulb':
        'Die Feuchtkugeltemperatur ist eine Temperatur, den dein Körper durchs Schwitzen minimal erreichen kann. Sie liegt unter der echten Lufttemperatur, und je näher beide beieinander liegen, desto weniger bringt das Schwitzen',
      'info.dewpoint':
        'Der Taupunkt ist eine eigene Größe und sagt, wie schwül sich die Luft anfühlt: ab etwa 15 °C wird es klamm.',

      'hour.rain': 'Regen (diese Stunde)',
      'hour.rainChance': 'Regenwahrscheinlichkeit',
      'hour.close': 'Schließen',
      'hour.past': 'Diese Stunde ist bereits vorbei.',

      'days.heading': 'Nächste Tage',
      'days.good': 'Gut für den Fursuit',
      'days.goodAllDay': 'Den ganzen Tag gut für den Fursuit',
      'days.noGood': 'Keine guten Fursuit-Stunden',
      'days.avoid': 'Meiden',
      'days.average': 'Tagesdurchschnitt',
      'days.partial': 'Erst {n} Std. Vorhersage verfügbar.',
      'days.noData': 'Keine Daten',
      'days.tapHint': 'Tippe auf einen Tag für die Stunden.',
      'days.today': 'Heute',
      'days.sun': 'Sonne',
      'days.tomorrow': 'Morgen',
      'days.pillLabel': 'Fursuiting-Index über {day}, Stunde für Stunde',
      'days.scaleLabel': 'Temperatur',

      'warnings.more': '+{n} weitere',
      'warnings.advance': 'VORABINFORMATION',
      'warnings.advanceNote': 'Vorabinformation: mögliches Unwetter, noch keine amtliche Warnung.',
      'warnings.noHazard': 'Amtlich, aber für Fursuiter keine Gefahr.',
      'warnings.noDanger': 'Keine Gefahr',
      'warnings.advanceShort': 'Vorabinfo',
      'sev.minor': 'Gering',
      'sev.moderate': 'Mäßig',
      'sev.severe': 'Schwer',
      'sev.extreme': 'Extrem',
      'radar.heading': 'Regenradar',
      'radar.showWarnings': 'Warngebiete anzeigen',
      'radar.updated': 'Aktualisiert {time}',
      'radar.offline': 'Neuste Radarbilder können gerade nicht geladen werden.',
      'radar.source': 'Welches Radar',
      'radar.src.dwd': 'DWD Deutschland',
      'radar.src.opera': 'OPERA Europa',
      'radar.src.mrms': 'NOAA USA',
      'radar.scan': 'Bild von {time}',
      'radar.unavailable': 'Das Radar ist gerade nicht erreichbar.',
      'radar.none': 'Für diesen Ort gibt es noch kein Regenradar.',
      'radar.lowSpec': 'Das Regenradar ist auf dieser Seite aus, um Daten zu sparen. Die Blitze sind weiter zu sehen.',
      'radar.light': 'leicht',
      'radar.lightning': 'Blitze',
      'radar.lightningNote': 'Blitze in den {minutes} Minuten bis {time}. Die Position kann einige km abweichen.',
      'radar.lightningFailed': 'Blitze können gerade nicht geladen werden.',
      'radar.heavy': 'stark',
      'map.twoFinger': 'Karte mit zwei Fingern bewegen.',
      'map.sources': 'Quellen',
      'map.allCredits': 'Alle Quellennachweise',
      'attr.title': 'Quellennachweise',
      'attr.tagline': 'Wessen Daten, Karten und Code wir nutzen, mit Lizenzen.',
      'attr.intro':
        'Gebaut auf offenen Daten. Der Index ist unserer; keiner dieser Dienste steht dafür ein.',
      'attr.loading': 'Liste wird geladen…',
      'attr.failed': 'Die Liste konnte nicht geladen werden. Versuch es gleich noch einmal.',

      'model.heading': 'Modellkarten',
      'model.validFor': 'Lauf {run}, zeigt {valid}',
      'model.clouds': 'Gesamtbedeckung',
      'model.temperature': '2-m-Temperatur',
      'model.wind': '10-m-Wind',
      'model.unavailable': 'Modellebene derzeit nicht verfügbar.',
      'model.run': 'Modelllauf',
      'model.step': 'Vorhersagestunde',
      'model.now': 'jetzt',
      'model.hoursAhead': '{n} Std. nach dem Modelllauf',
      'model.play': 'Vorhersagestunden abspielen',
      'model.pause': 'Pause',
      'model.speed': 'Abspieltempo {n}× (klicken zum Wechseln)',
      'model.stepFailed': 'nicht geladen, klicken für einen neuen Versuch',
      'model.rain': 'Niederschlag',
      'model.windNote': 'Pfeile zeigen die Windrichtung.',
      'model.pollen': 'Pollen',
      'model.daysAhead': '{n} Tage nach dem Modelllauf',
      'model.today': 'heute',
      'model.stepDay': 'Vorhersagetag',
      'model.gusts': '10-m-Böen',
      'model.pressure': 'Bodendruck',
      'model.humidity': '2-m-Feuchte (relativ)',
      'model.cape': 'CAPE',
      'model.snow': 'Schneefall',
      'model.feels': 'Gefühlte Temperatur',
      'model.dewpoint': '2-m-Taupunkt',
      'model.sun': 'Globalstrahlung',
      'model.fog': 'Sichtweite',
      'model.layers': 'Tiefe, mittlere, hohe Wolken',
      'model.freezing': 'Nullgradgrenze',
      'model.snowdepth': 'Schneehöhe',
      'model.t850': '850 hPa Temperatur + Bodendruck',
      'model.upper': '500 hPa Geopotential + Bodendruck',
      'model.jet': '300 hPa Wind (Jet)',
      'model.overview': 'Übersicht',
      'maps.what': 'Parameter',
      'maps.group.surface': 'Boden',
      'maps.group.precip': 'Wolken und Niederschlag',
      'maps.group.upper': 'Höhe',
      'maps.group.convection': 'Konvektion',
      'maps.group.pollen': 'Pollen',
      'maps.group.overview': 'Übersicht',
      'maps.runValid': '{model} Lauf {run}, gültig {valid} (T+{lead})',
      'maps.layer.low': 'Tief',
      'maps.layer.mid': 'Mittel',
      'maps.layer.high': 'Hoch',
      'maps.note.feels': 'Wie warm sich die Luft in 2 m mit Feuchte und Wind anfühlt, ohne Sonne.',
      'maps.note.dewpoint': 'Taupunkt in 2 m. Ab 16 °C wird es schwül, ab 20 °C drückend: Im Suit trocknet der Schweiß nicht mehr.',
      'maps.note.sun': 'Sonnenstrahlung am Boden, Mittel der Stunde davor. Starke Sonne heizt einen dunklen Suit schnell auf.',
      'maps.note.fog': 'Sichtweite unter 5 km. Unter 1 km ist Nebel, unter 200 m dichter Nebel.',
      'maps.note.layers': 'Tiefe Wolken weiß, mittelhohe grauviolett, hohe Zirren blau. Wo sie sich überlagern, liegt die tiefere oben.',
      'maps.note.freezing': 'Höhe der 0-°C-Grenze über dem Meer. Schnee kann etwa 300 m tiefer fallen.',
      'maps.note.snowdepth': 'Schneehöhe laut Modell.',
      'maps.note.t850': 'Farben: Temperatur in 850 hPa, etwa 1,5 km hoch, die Luftmasse ohne Tagesgang. Linien: Bodendruck alle 4 hPa.',
      'maps.note.upper': 'Farben: Höhe der 500-hPa-Fläche in Dekametern, etwa 5,5 km hoch: Tröge tief und violett, Rücken hoch und rot. Linien: Bodendruck alle 4 hPa.',
      'maps.note.jet': 'Wind in 300 hPa, etwa 9 km hoch, ab 100 km/h. Pfeile mit dem Wind.',
      'maps.note.overview': 'Farben: Temperatur in 2 m in Stufen von 2 °C. Grauweiß: Wolken ab 3/8. Blau bis Rot: Regen, Weiß bis Violett: Schnee, ab 0,1 mm pro Stunde. Weiße Linien: Bodendruck alle 4 hPa, H Hoch und T Tief mit Kerndruck. Schwarze Linien: Höhe der 500-hPa-Fläche alle 4 gpdm, etwa 5,5 km hoch.',
      'maps.readout.rain': 'Regen',
      'maps.readout.snow': 'Schnee',
      'maps.model': 'Modell',
      'maps.why.not_offered': 'auf dieser Seite nicht angeboten',
      'maps.why.unavailable': 'gerade nicht verfügbar',
      'maps.why.lacks': 'kein {what} in diesem Modell',
      'maps.why.needs': 'Kein Modell hier hat das.',
      'maps.lines': 'Linien',
      'maps.fullscreen': 'Vollbild',
      'maps.exitFullscreen': 'Vollbild verlassen',
      'maps.notOffered': 'Keine Karten verfügbar: frag die Admins',
      'maps.lowSpec': 'Die Karten sind auf dieser Seite aus, um Daten zu sparen',
      'maps.lowSpecTitle': 'Keine Karten auf dieser Seite',
      'maps.lowSpecText': 'Diese Seite läuft sparsam, um Daten zu sparen, deshalb sind die Modellkarten aus. Die Vorhersage ist dieselbe wie immer.',
      'maps.linesNote': 'Die Linien verbinden Orte gleichen Werts.',
      'maps.note.clouds': 'Bewölkung in Achteln, darüber der Regen, der aus ihr fällt.',
      'maps.note.rain': 'Regen und Schnee als Wasser, je Stunde.',
      'maps.note.temperature': 'In 2 m Höhe. Linien alle 2 Grad, beschriftet alle 4 °C.',
      'maps.note.wind': 'Mittlerer Wind in 10 m.',
      'maps.note.gusts': 'Stärkste Böe der Stunde in 10 m.',
      'maps.note.pressure': 'Auf Meereshöhe. Linien (Isobaren) alle 2 hPa, beschriftet alle 4; der Wind weht ungefähr an ihnen entlang.',
      'maps.note.humidity': 'Relative Luftfeuchte in 2 m.',
      'maps.note.cape': 'Die Energie, die eine aufsteigende Gewitterwolke nutzen könnte. Hohe Werte machen Gewitter möglich, nicht sicher.',
      'maps.note.snow': 'Neuschnee, 7 mm Schnee auf 1 mm Wasser.',
      'pollen.hazel': 'Hasel',
      'pollen.alder': 'Erle',
      'pollen.birch': 'Birke',
      'pollen.grasses': 'Gräser',
      'pollen.ragweed': 'Ambrosia',
      'pollen.mugwort': 'Beifuß',
      'pollen.olive': 'Olive',
      'model.alder': 'Erlenpollen',
      'model.birch': 'Birkenpollen',
      'model.grasses': 'Gräserpollen',
      'model.mugwort': 'Beifußpollen',
      'model.olive': 'Olivenpollen',
      'model.ragweed': 'Ambrosiapollen',
      'model.hazel': 'Haselpollen',
      'maps.pollenDaily': 'Tagesmittel',
      'maps.empty.title': 'Keine Karten verfügbar',
      'maps.empty.text': 'Die Admins dieser Seite haben keine Karten eingeschaltet. Frag sie, wenn du welche möchtest: Sie wählen sie im Admin unter Karten.',
      'maps.empty.pollen': 'Pollen für Deutschland gibt es trotzdem: Wähle oben mit dem Allergie-Knopf ein Allergen.',
      'pollen.notInSeason':
        '{species} hat gerade keine Saison. Der DWD veröffentlicht sie vom {start} bis {end}.',
      'pollen.level.low': 'Gering',
      'pollen.level.moderate': 'Mäßig',
      'pollen.level.high': 'Hoch',
      'pollen.level.very_high': 'Sehr hoch',
      'pollen.source': 'ICON-ART Tagesmittel, DWD.',
      'pollen.caveat':
        'Lediglich Forschungsdaten. Der DWD weist darauf hin, dass sie für klinische Zwecke nicht geeignet sind. Die Stufen gering/hoch stammen von dieser Seite.',
      'footer.updated': 'Aktualisiert {when}',
      'footer.mosmixRun': 'MOSMIX-Lauf {when}',
      'footer.modelRun': '{model}-Lauf {when}',
      'footer.modelRunUnconfirmed': '{model}: Lauf nicht bestätigt',
      'footer.viaOpenMeteo': 'über Open-Meteo',
      'footer.degraded': 'Gerade nicht verfügbar: {sources}',
      'footer.data': 'Wetterdaten',
      'footer.mapData': 'Kartendaten',
      'footer.display': 'Info-Kiosk',
      'footer.api': 'WeatherFur API',
      'footer.disclaimer':
        'Ein ehrenamtliches Projekt, nicht die offizielle Seite einer Con. Amtliche Warnungen und die Ansagen deiner Con gehen vor.',
      'footer.notifications': 'Eurofurence Notifications',
      'footer.builtBy': 'Gebaut von',
      'footer.joinDiscord': 'Zu unserem Discord',
      'footer.source': 'Quellcode',
      'footer.units': 'Einheiten',
      'footer.rain': 'Regen',
      'footer.clock': 'Uhrzeit',
      'footer.wind': 'Wind',
      'footer.privacy': 'Datenschutz',
      'footer.embed': 'Widget für deine Seite',
      'footer.feedback': 'Feedback',
      'footer.sources': 'Quellen dieser Vorhersage',
      'footer.attributions': 'Quellennachweise',
      'footer.discord': 'Discord: Ideen und Vorschläge',
      'home.runDiscord': 'Vorschläge auf Discord',
      'home.runKicker': 'Open Source',
      'home.runTitle': 'Willst du Vorhersagen für deinen Ort?',
      'home.runAsk': 'Ja, mein Event eintragen',
      'home.runCodeLook': 'Zum Code',
      'home.runFact1': 'Kostenlos',
      'home.runFact1Text': 'Open Source (MIT), keine Werbung, keine Konten',
      'home.runFact2': 'Info-Kiosk',
      'home.runFact2Text': 'Eine Live-Wettertafel für die Bildschirme vor Ort',
      'home.runFact3': 'Instanzen und Hub',
      'home.runFact3Text': 'Betreibt eure eigene Kopie, eure Events erscheinen trotzdem hier',
      'home.runFact4': 'Docker',
      'home.runFact4Text': 'Ein Container: docker compose up -d',
      'home.runLead': 'Deine Con, dein Furmeet oder Furwalk, überall auf der Welt. Sag uns auf Discord Bescheid und wir tragen es kostenlos bei Weatherfur ein, oder betreibt eure eigene Kopie.',
      'home.runStep1': 'Image bauen',
      'home.runStep2': 'Im Admin einrichten',
      'home.runStep3': 'Für die Con öffnen',
      'home.runCode': 'Zum Code',
      'home.runWidget': 'Oder das Widget einbinden',
      'home.runJoin': 'Beim Projekt mitmachen',
      'home.runJoinIntro': 'Es gibt drei Wege. Alle sind kostenlos, und keiner braucht ein Konto für eure Gäste.',
      'home.runJoin1Title': 'Selbst betreiben',
      'home.runJoin1': 'Eure Con betreibt Weatherfur auf einem eigenen Rechner, in einem Docker-Container. Ein kleiner Server oder ein Raspberry Pi reicht. Gebiet, Vorhersagemodelle und Events stellt ihr auf eurer Admin-Seite ein, und eure Furcaster posten auf eurer Instanz.',
      'home.runJoin2Title': 'Auf die Karte',
      'home.runJoin2': 'Eure Instanz bietet ihre Events dem Weatherfur-Hub auf weatherfur.org an: Schickt uns ihre Adresse, dann nimmt der Admin des Hubs sie auf und gibt jedes neue Event frei. Der Hub liest nur eure öffentliche Eventliste und schreibt nie zu euch. Entfernt ihr im Admin den Haken bei „Show us in the Weatherfur hub“, verschwinden eure Events beim nächsten Lesen vom Hub.',
      'home.runJoin3Title': 'Oder wir hosten es',
      'home.runJoin3': 'Kein Server, keine Zeit? Schickt uns Name, Daten, Ort, Website und Logo eures Events. Wir nehmen es auf diese Seite, und seine Vorhersage öffnet zwei Wochen vor eurem ersten Tag.',
      'home.runHowTitle': 'Eigene Instanz mit Docker',
      'home.runHow1': 'Code holen und das Image bauen. Jeder Rechner mit Docker geht, x86 oder ARM.',
      'home.runHow2': 'Einen Ordner für die Instanz anlegen, Compose-Datei und eigenen Datenordner hinein, starten.',
      'home.runHow3': 'http://<dein Server>:8000/admin aus demselben Netz öffnen. Der erste Besuch setzt das Admin-Passwort. Dann Gebiet und Modelle wählen, den Veranstaltungsort eintragen und euer Event anlegen. Aus dem Internet antwortet der Admin nie.',
      'home.runHow4': 'Für die Con öffnen: einen Reverse Proxy oder Tunnel mit HTTPS vor Port 8000 setzen und die Eventseite auf eurer Website verlinken.',
      'home.runHowNote': 'Alles, was eure Instanz speichert, liegt in data/: diesen Ordner sichern. Zum Aktualisieren den Code holen und neu bauen; die Daten bleiben.',
      'home.runHowMore': 'Die ganze Anleitung',
      'home.runJoinContact': 'Schreib uns',
      'home.furcastDiscord': 'Zu unserem Discord',
      /* The furcasters on the front page (the hand) and on /furcasters
         (clean round 2026-12-13). Con, Suit and Parade stay loanwords. */
      'home.furcastKicker': 'Neu auf den Cons',
      'home.furcastTitle': 'Furcaster',
      'home.furcastLead': 'Wetter-Freiwillige auf der Con. Frag sie vor Ort: Hält das Wetter bis zur Parade? Soll der Suit noch eine Stunde warten?',
      'home.furcastSpecialty': 'Spezialgebiet',
      'home.furcastJoin': 'Furcaster werden',
      'home.furcastJoinNote': 'Du magst Wetter und fährst auf eine Con? Hilf den Leuten um dich herum, ihren Tag zu planen.',
      'home.furcastLeadType': 'Lead-Furcaster',
      'home.furcastType': 'Furcaster',
      'home.furcastRegion': 'Region',
      'home.furcastCardNo': 'Nr. {n}',
      'home.furcastDegree': 'Abschluss',
      'home.degree1': 'Hobby-Meteorologie',
      'home.degree2': 'Bachelor',
      'home.degree3': 'Master',
      'rail.furcasters': 'Furcaster',
      'lang.label': 'Sprache',
      'site.name': 'Weatherfur',
      'site.tagline': 'Wetter für Furry-Conventions und -Events, mit Suit oder ohne.',
      'site.intro': 'Wähle, was du trägst, dann dein Event. Jede Bewertung wird für deinen Suit berechnet, vom Fullsuit bis ganz ohne.',
      'nav.events': 'Alle Events',
      'ov.suitHeading': 'Was trägst du?',
      'ov.suitNote': 'Nur in diesem Browser gespeichert. Jede Bewertung auf der Seite richtet sich danach.',
      'ov.spotlight': 'Partner',
      'ov.conventionsNote': 'Mehrere Tage lang. Die Vorhersage öffnet {days} Tage vor dem ersten Tag.',
      'ov.eventsNote': 'Meist ein Tag oder ein Abend.',
      'ov.noConventions': 'Gerade stehen keine Partner-Conventions an.',
      'ov.noEvents': 'Gerade stehen keine Events an.',
      'ov.weather': 'Wetter',
      'ov.website': 'Website',
      'ov.sample': 'Beispiel',
      'ov.sampleNote': 'Ausgedachter Eintrag, zeigt nur das Layout',
      'ov.tbc': 'Termin noch nicht bestätigt',
      'ov.via': 'bei {name}',
      'ov.viaStale': 'bei {name}, zuletzt gelesen am {date}',
      'ov.viaNote': 'Eigene Weatherfur-Instanz: der Link öffnet ihre Seite',
      'ov.rainTitle': 'Regenwahrscheinlichkeit: {p} % in der nassesten Stunde des Tages',
      'ov.error': 'Die Events konnten nicht geladen werden',
      'ov.legend': 'Index für {suit}:',
      'tier.convention': 'Convention',
      'tier.event': 'Event',
      'kind.convention': 'Convention',
      'kind.dance': 'Dance',
      'kind.furwalk': 'Furwalk',
      'kind.meet': 'Treffen',
      'kind.party': 'Party',
      'kind.other': 'Event',
      'status.locked': 'Vorhersage ab {date}',
      'status.lockedShort': 'Ab {date}',
      'status.longrange': 'Langfrist-Ausblick: kommt bald',
      'status.longrangeShort': 'Langfrist',
      'status.partial': 'Vorhersage für die ersten Tage',
      'status.forecast': 'Vorhersage',
      'status.live': 'Läuft gerade',
      'status.past': 'Dieses Event ist vorbei',
      'status.dayPast': 'Vorbei',
      'status.unavailable': 'Vorhersage gerade nicht verfügbar',
      'role.arrival': 'Anreise',
      'role.departure': 'Abreise',
      'role.day': 'Tag {n}',
      'ev.daysHeading': 'Während des Events',
      'ev.clockPlace': 'in {place}',
      'ev.clockTitle': 'Die Uhrzeit am Ort der Con',
      'ev.daysNote': 'Jeder Tag bewertet über seine Stunden bei Tageslicht. Tippe auf einen Tag für die Stunden.',
      'ev.lockedTitle': 'Noch zu früh für eine Vorhersage',
      'ev.lockedBody': 'Die Vorhersage für {event} öffnet {days} Tage vor Beginn, am {date}. Vorher wäre jede Vorhersage geraten.',
      'ev.longrangeTitle': 'Langfrist-Ausblick',
      'ev.longrangeBody': 'Diese Tage liegen im {days}-Tage-Fenster, aber hinter der stündlichen DWD-Vorhersage, die etwa zehn Tage reicht. Ein Langfrist-Ausblick dafür ist in Arbeit.',
      'ev.pastTitle': 'Dieses Event ist vorbei',
      'ev.pastBody': 'Schau, was als Nächstes ansteht.',
      'ev.unavailableTitle': 'Gerade keine Vorhersage',
      'ev.unavailableBody': 'Der DWD war für diesen Ort nicht erreichbar. Die Seite versucht es von selbst wieder.',
      'ev.noWarnings': 'Amtliche Warnungen gibt es hier noch nicht.',
      'ev.restrictedTab': 'Hier sagt nur der staatliche Wetterdienst vorher',
      'ev.restrictedTitle': 'Hier keine Vorhersage von uns',
      'ev.restrictedBody': 'Das Wettergesetz hier erlaubt nur {issuer}, Vorhersagen zu veröffentlichen. Daran halten wir uns, deshalb zeigt diese Seite keine eigene Vorhersage. Deren amtliche Warnungen geben wir hier unverändert weiter, wo diese Seite sie lesen kann.',
      'ev.restrictedLink': 'Die Vorhersage von {issuer}',
      'warnings.elsewhere': 'Die amtlichen Warnungen für diesen Ort können wir hier nicht zeigen. {issuer} hat sie.',
      'warnings.elsewhereLink': 'Amtliche Warnungen öffnen',
      'maps.restricted': 'Hier keine Karten: nur der staatliche Wetterdienst sagt vorher',
      'maps.restrictedTitle': 'Keine Karten für dieses Event',
      'maps.restrictedText': 'Das Wettergesetz hier erlaubt nur dem staatlichen Wetterdienst, Vorhersagen zu veröffentlichen, und Modellkarten wären eine. Die Vorhersageseite verlinkt seine.',
      'maps.rawOutput': 'Rohe Modelldaten, so weitergegeben, wie das Modell sie liefert. Sie können stark danebenliegen. Vorhersagen und Warnungen gibt es bei der Japan Meteorological Agency.',
      'warnings.issuedBy': 'Herausgegeben von {issuer}, {when}.',
      'warnings.issuedByNoTime': 'Herausgegeben von {issuer}.',
      'warnings.original': 'Das Original',
      'ev.liveNote': 'Das Event läuft: hier das Wetter von jetzt.',
      'ev.station': 'Vorhersage der DWD-Station {station}',
      'ev.observedAt': '„Jetzt“ wird gemessen in {station} ({source}, {km} km).',
      'ev.observedAtNoKm': '„Jetzt“ wird gemessen in {station} ({source}).',
      'ev.models': 'Vorhersage aus {models}.',
      'ev.modelsThen': ', danach ',
      'ev.probabilityFrom': 'Regenwahrscheinlichkeit aus {models}.',
      'ev.interpolatedFrom': 'Ab {when} sind die Stunden zwischen den 3- oder 6-stündlichen Modellschritten von Open-Meteo interpoliert.',
      'ev.links': 'Links',
      'ev.scoredFor': 'Bewertet für',
      'ev.change': 'Ändern',
      'fsi.why': 'Wie kommt die Zahl zustande?',
      'suit.presetsLabel': 'Suit-Profil',
      'suit.preset.none': 'Ohne Suit',
      'suit.preset.partial': 'Partial',
      'suit.preset.fullpartial': 'Full Partial',
      'suit.preset.fullsuit': 'Fullsuit',
      'suit.preset.custom': 'Eigenes',
      'suit.part.head': 'Kopf',
      'suit.part.body': 'Bodysuit',
      'suit.part.handpaws': 'Handpfoten',
      'suit.part.feetpaws': 'Fußpfoten',
      'suit.part.tail': 'Schweif',
      'suit.hint': 'Tippe die Teile an, die du trägst, an der Figur oder in der Liste.',
      'suit.noneHint': 'Normale Kleidung: eine Bewertung für draußen',
      'suit.figureLabel': 'Suit-Teile. Antippen schaltet sie an oder aus.',
      'suit.customise': 'Anpassen',
      'suit.customiseDone': 'Fertig',
      'suit.indexSuited': 'Fursuiting Index',
      'suit.indexPlain': 'Draußen-Index',
      'tips.heading': 'Weatherfur unterstützen',
      'tips.body': 'Wenn es dir hilft, freut sich das Projekt über ein Trinkgeld für Hosting und Arbeit.',
      'tips.button': 'Trinkgeld geben',
      'nav.guide': 'Beschreibung der Seite',
      'ov.scoresFor': 'Bewertet für',
      'ov.done': 'Fertig',
      'ov.nextUp': 'Als Nächstes',
      'ov.happeningNow': 'Läuft gerade',
      'ov.opensIn': 'Vorhersage in {n} Tagen.',
      'ov.calendar': 'Die nächsten zwei Wochen',
      'ov.calendarNote': 'Vorhersagen öffnen {days} Tage vorher. Gestrichelte Tage liegen hinter der stündlichen Vorhersage.',
      'ov.calendarEmpty': 'In den nächsten zwei Wochen steht nichts an.',
      'ov.filterAll': 'Alle',
      'kinds.convention': 'Conventions',
      'kinds.dance': 'Dances',
      'kinds.furwalk': 'Furwalks',
      'kinds.meet': 'Treffen',
      'kinds.party': 'Partys',
      'kinds.other': 'Sonstiges',
      'ov.map': 'Wo',
      'ov.guideTitle': 'Neu beim Wetter?',
      'ov.guideBody': 'Der Wetter-Guide erklärt jede Zahl auf dieser Seite in einfachen Worten.',
      'ov.guide1': 'Was der Index bedeutet und warum er für deinen Suit anders ist',
      'ov.guide2': 'Was „40 % Regenwahrscheinlichkeit“ wirklich heißt',
      'ov.guide3': 'Wie du an heißen Tagen im Suit sicher bleibst',
      'ov.guideLink': 'Zum Wetter-Guide',
      'ov.partnerTitle': 'Du veranstaltest eine Con, einen Dance oder Furwalk?',
      'ov.partnerBody': 'Lass dein Event eintragen. Kostenlos, und niemand bezahlt für einen Platz hier.',
      'ov.partner1': 'Eine Vorhersage-Seite für dein Event, zwei Wochen im Voraus',
      'ov.partner2': 'Eine Vorstellung in deinen eigenen Worten und ein Link zu deiner Seite',
      'ov.partner3': 'Ein Wetter-Widget für deine eigene Website',
      'ov.partnerLink': 'Kontakt aufnehmen',
      'bring.heading': 'Mitnehmen',
      'bring.cardHeading': 'Was mitnehmen',
      'bring.allDays': 'alle Tage',
      'bring.nothing': 'Nichts Besonderes: der Jahreszeit entsprechend anziehen',
      'bring.rain': 'Schirm oder Regenjacke',
      'bring.rainSuit': 'Regenponcho',
      'bring.warm': 'Eine warme Schicht',
      'bring.warmSuit': 'Warme Kleidung',
      'bring.water': 'Viel Wasser',
      'bring.waterSuit': 'Wasser und Kühlpausen',
      'bring.sun': 'Sonnenschutz',
      'bring.sunSuit': 'Schatten für Pausen: Fell saugt Sonne auf',
      'bring.wind': 'Loses gut festmachen',
      'bring.windSuit': 'it fuckem wimdy',
      'bring.nothingShort': 'Nichts Besonderes',
      'bring.short.rain': 'Schirm',
      'bring.short.rainSuit': 'Regenschutz',
      'bring.short.warm': 'Warme Schicht',
      'bring.short.warmSuit': 'Warme Schicht',
      'bring.short.water': 'Wasser',
      'bring.short.waterSuit': 'Wasser',
      'bring.short.sun': 'Sonnenschutz',
      'bring.short.sunSuit': 'Schatten',
      'bring.short.wind': 'Loses sichern',
      'bring.short.windSuit': 'it fuckem wimdy',
      'footer.howScore': 'Wie die Zahl entsteht',
      'footer.listEvent': 'Event eintragen',
      'support.button': 'Unterstütze das Projekt!',
      'support.short': 'Unterstützen',
      'ev.about': 'Über {name}',
      'guide.title': 'Beschreibung der Seite',
      'home.navEvents': 'Events',
      'home.moreTitle': 'So funktioniert es, Furcaster und mehr',
      'ev.jumpNext': 'Nächste 24 Stunden',
      'ev.jumpFirst': 'Die ersten {n} Stunden',
      'ev.jumpDays': 'Während des Events',
      'fsi.firstHoursHeading': 'Die ersten {n} Stunden von {event}',
      'view.label': 'Ansicht',
      'fb.question': 'Wie zufrieden bist du mit dieser Vorhersage?',
      'fb.hint': 'Schieb den Regler',
      'fb.h1': 'Sehr unzufrieden',
      'fb.h2': 'Unzufrieden',
      'fb.h3': 'Geht so',
      'fb.h4': 'Zufrieden',
      'fb.h5': 'Sehr zufrieden',
      'fb.valuetext': '{n} von 5, {word}',
      'fb.more': 'Noch etwas dazu? (freiwillig)',
      'fb.whatOff': 'Was hat nicht gepasst? (freiwillig)',
      'fb.done': 'Fertig',
      'fb.like': 'Gefällt mir',
      'fb.dislike': 'Gefällt mir nicht',
      'fb.thanks': 'Danke!',
      'fb.failed': 'Das hat nicht geklappt. Bitte versuch es noch einmal.',
      'fb.why': 'Was war daran falsch?',
      'fb.send': 'Senden',
      'fb.close': 'Jetzt nicht',
      'view.easy': 'Einfach',
      'view.full': 'Details',
      'mini.radar': 'Regen und Blitze',
      'mini.maps': 'Wolken und Regen',
      'mini.stations': 'Gemessen in der Nähe',
      'mini.dew': 'Taup. {t}',
      'mini.calm': 'windstill',
      'now.switch': 'Jetzt gerade',
      'now.measured': 'Gemessen',
      'now.forecast': 'Vorhersage',
      'now.noStation': 'Keine Station in der Nähe meldet gerade',
      'now.fell': '{mm} in der letzten Stunde',
      'info.button': 'Was bedeuten die Farben?',
      'info.title': 'Fursuiting Index (FSI)',
      'info.what': 'Wie angenehm und sicher es im Suit draußen ist, von 0 bis 10. Gewichtet werden Hitze, Regen, Wind und feuchte Luft, passend zum gewählten Outfit.',
      'info.worst': 'Hitze und Regen können ihn auch allein nach unten ziehen: Eine trockene, ruhige Stunde hilft bei 35 °C nicht.',
      'lr.sum.head': 'Kurz gesagt',
      'lr.sum.score': 'Ein typischer Tag erreicht {score} ({label}).',
      'lr.sum.temps': 'Tagsüber werden es meist {hi}, nachts geht es auf {lo} herunter.',
      'lr.sum.rain': 'An etwa {n} der {days} Tage ist Regen zu erwarten.',
      'lr.sum.rainOne': 'Das Event dauert einen Tag; an {p}% solcher Tage gab es Regen.',
      'lr.sum.rainFew': 'Wahrscheinlich ist keiner der {days} Tage ein Regentag: An {p}% solcher Tage fiel Regen.',
      'lr.sum.lean': 'Laut dem Ausblick des ECMWF wird es eher {lean} als üblich.',
      'lr.sum.and': '{a} und {b}',
      'lr.sum.warmer': 'wärmer',
      'lr.sum.cooler': 'kühler',
      'lr.sum.wetter': 'nasser',
      'lr.sum.drier': 'trockener',
      'lr.sum.noLean': 'Der Ausblick des ECMWF sieht nichts Ungewöhnliches.',
      'lr.sum.then': '{from} bis {to} waren diese Tage {d} kühler und erreichten {score}.',
      'lr.sum.thenSame': '{from} bis {to} erreichten diese Tage {score}.',
      'lr.hiLo': 'Übliche Höchsttemperatur am Tag und Tiefsttemperatur in der Nacht',
      'lr.rainDays': 'Regen an {n} von {days} Tagen',
      'lr.ranges': 'Womit an einem Tag zu rechnen ist',
      'lr.rangeHigh': 'Höchstwert am Tag',
      'lr.rangeLow': 'Tiefstwert in der Nacht',
      'lr.rangeRain': 'Regentage',
      'lr.rangeNote': 'Acht von zehn Tagen lagen dazwischen.',
      'lr.fromTo': '{a} bis {b}',
      'lr.then.title': 'Damals, heute und bis 2050',
      'lr.fact.high': 'Höchstwert am Tag',
      'lr.fact.low': 'Tiefstwert in der Nacht',
      'lr.fact.wet': 'Regentage',
      'lr.fact.hot': 'Tage ab 30 °C',
      'lr.fact.muggy': 'Schwüle Tage',
      'lr.fact.frost': 'Frostnächte',
      'lr.map.high': 'H',
      'lr.map.low': 'T',
      'lr.map.colder': 'kälter als üblich',
      'lr.map.warmer': 'wärmer als üblich',
      'lr.map.none': 'kein klares Muster: {p}%',
      'lr.bigPicture': 'Das große Ganze',
      'lr.regimes': 'Wetterregime über Nordatlantik und Europa',
      'lr.regime.nao_plus': 'NAO+',
      'lr.regime.nao_minus': 'NAO−',
      'lr.regime.blocking': 'Blockierung',
      'lr.regime.atlantic_ridge': 'Atlantischer Rücken',
      'lr.regimeSplit': 'Noch sticht kein Muster heraus: Die Vorhersagen sind sich uneinig.',
      'lr.regimeLead.nao_plus': 'Am ehesten starke Westwinde: mild, nass und windig im Nordwesten.',
      'lr.regimeLead.nao_minus': 'Am ehesten schwache Westwinde: kälter und trockener im Norden, nasser im Süden.',
      'lr.regimeLead.blocking': 'Am ehesten ein blockierendes Hoch über Skandinavien: beständig; kalt im Winter, heiß im Sommer.',
      'lr.regimeLead.atlantic_ridge': 'Am ehesten ein Hoch über dem Atlantik: Nordwestwind, kühl und in West- und Mitteleuropa oft trocken.',
      'lr.rg.intro': 'Das Wetter über dem Atlantik stellt sich gern für Tage auf eines von vier Mustern ein. Welches es ist, entscheidet, wer den Regen abbekommt. So wahrscheinlich ist jedes während des Events, und das bringt es meist.',
      'lr.rg.nao_plus': 'Starke Westwinde: Im Norden folgt ein Atlantiktief dem anderen, im Süden ist es ruhig.',
      'lr.rg.nao_minus': 'Schwache Westwinde: Von Norden und Osten kommt kalte Luft herein, die Tiefs nehmen den südlichen Weg.',
      'lr.rg.blocking': 'Ein großes Hoch über Nordeuropa steht den Westwinden im Weg. Das Wetter ändert sich tagelang kaum.',
      'lr.rg.atlantic_ridge': 'Ein Hoch über dem Atlantik lenkt die Tiefs nördlich herum, dahinter fließt kühle Luft nach Süden.',
      'lr.eff.warmer': '{d} wärmer',
      'lr.eff.colder': '{d} kälter',
      'lr.eff.tempSame': 'übliche Temperaturen',
      'lr.eff.muchWetter': 'viel nasser',
      'lr.eff.wetter': 'nasser',
      'lr.eff.rainSame': 'üblicher Regen',
      'lr.eff.drier': 'trockener',
      'lr.eff.muchDrier': 'viel trockener',
      'lr.rg.method': 'Die Karten zeigen das echte mittlere Wetter an den Tagen jedes Musters von {from} bis {to} (NCEP/NCAR-Reanalyse), für diese Jahreshälfte.',
      'lr.qg.title': 'Sieh zu, wie so etwas entsteht',
      'lr.qg.block': 'Blockierendes Hoch',
      'lr.qg.westerly': 'Westwinde',
      'lr.qg.day': 'Tag {n}',
      'lr.qg.aria': 'Ein kleines Wettermodell in Bewegung: Hochs, Tiefs und Isobaren über Europa',
      'lr.qg.failed': 'Das Modell wurde nicht geladen',
      'lr.qg.note': 'Ein kleines Demo-Modell, das auf deinem Gerät rechnet: Ein blockierendes Hoch hält die Tiefs etwa vier Tage auf, dann setzen sich die Westwinde durch.',
      'easy.hours': 'Stunde für Stunde',
      'easy.morning': 'vormittags',
      'easy.afternoon': 'nachmittags',
      'easy.evening': 'abends',
      'easy.lowest': 'Tiefster Wert {score}',
      'easy.scoreAria': '{when}: {label}, {score} von 10',
      'home.runGithub': 'Weatherfur auf GitHub',
      'home.navHow': 'So funktioniert’s',
      'home.navOrganisers': 'Für Veranstalter',
      'home.kicker': 'Damit du nicht im Regen stehst auf der nächsten Con',
      'home.title': 'Sei aufs Wetter vorbereitet',
      'home.startsIn': 'Beginnt in {n} Tagen',
      'home.startsTomorrow': 'Beginnt morgen',
      'home.lead': 'Eine Zahl von 0 bis 10 für jedes Furry-Event, im Suit oder ohne.',
      'home.factEvents': 'Partner-Events',
      'home.factDays': 'Tage im Voraus',
      'home.factScore': 'eine einfache Zahl',
      'home.factData': 'amtliche Daten',
      'home.ctaEvents': 'Kommende Events',
      'home.ctaHow': 'So entsteht die Zahl',
      'home.free': 'Gratis und Open Source. Mach mit!',
      'home.trusted': 'Auch von anderen Conventions genutzt!',
      'home.nowMeasured': 'Gerade in {place}, gemessen {time}',
      'home.nowForecast': 'Gerade in {place}, Vorhersage für {time}',
      'home.rainChance': 'Regen',
      'home.next24': 'Nächste 24 Stunden',
      'home.fullForecast': 'Ganze Vorhersage',
      'home.prevEvent': 'Vorheriges Event',
      'home.nextEvent': 'Nächstes Event',
      'home.howKicker': 'So funktioniert’s',
      'home.howTitle': 'Aus dem Wetter wird eine Entscheidung',
      'home.how1Title': 'Eine Zahl von 0 bis 10',
      'home.how1Body': 'Hitze, Regen, Wind und Schwüle, gewichtet für stundenlanges Draußensein. 10 ist perfekt, 0 heißt drinnen bleiben. Die Farbe sagt es auf einen Blick.',
      'home.how2Title': 'Bewertet für das, was du trägst',
      'home.how2BodyEvent': 'Dasselbe Wetter auf der {event}, für drei verschiedene Outfits:',
      'home.how2BodyNow': 'Dasselbe Wetter gerade bei der {event}, für drei verschiedene Outfits:',
      'home.how2BodyPlain': 'Fullsuit, Partial und normale Kleidung erleben dasselbe Wetter sehr unterschiedlich.',
      'home.how2Note': 'Dein eigenes, bis auf einzelne Teile, wählst du auf jeder Event-Seite.',
      'home.how3Title': 'Zwei Wochen im Voraus',
      'home.how3Body': 'Jedes Event bekommt eine eigene Vorhersage-Seite, mit jedem Tag bewertet und einer Packliste.',
      'home.how3a': '14 Tage',
      'home.how3aText': 'vorher: die Event-Seite öffnet',
      'home.how3b': '10 Tage',
      'home.how3bText': 'vorher: Vorhersage Stunde für Stunde',
      'home.how3c': 'Am Tag',
      'home.how3cText': 'aktuelle Lage und Warnungen',
      'home.eventsTitle': 'Conventions und Events',
      'ex.world': 'Welt',
      'ex.crumbsLabel': 'Wo auf der Karte',
      'ex.search': 'Nach Name, Stadt oder Land suchen',
      'ex.searchFor': '„{q}“',
      'ex.noMatch': 'Kein Event passt zu „{q}“.',
      'ex.reset': 'Zurück zum Globus',
      'ex.sortLabel': 'Sortieren nach',
      'ex.sortAttendance': 'Teilnehmende',
      'ex.sortDate': 'Datum, nächste zuerst',
      'ex.sortName': 'Name',
      'ex.none': 'Noch keine Events',
      'ex.yours': 'Deine Convention?',
      'ex.elsewhere': 'Auf den anderen Kontinenten noch nichts.',
      'ex.oneCon': '1 Convention',
      'ex.cons': '{n} Conventions',
      'ex.oneEvent': '1 Event',
      'ex.events': '{n} Events',
      'ex.legendClimate': 'Klima (mehr als ein Monat voraus)',
      'ex.legendLater': 'Noch keine Stundenvorhersage',
      'ex.continent.EU': 'Europa',
      'ex.continent.NA': 'Nordamerika',
      'ex.continent.SA': 'Lateinamerika',
      'ex.continent.AF': 'Afrika',
      'ex.continent.AS': 'Asien',
      'ex.continent.OC': 'Ozeanien',
      'home.orgKicker': 'Für Veranstalter',
      'home.fsiNow': 'FSI jetzt',
      'home.fsiTypical': 'FSI',
      'home.factWeather': 'Wetter',
      'home.factTemp': 'Temperatur',
      'home.factRain': 'Niederschlag',
      'home.factPressure': 'Luftdruck',
      'home.rainChance': '{p}% Wahrscheinlichkeit',
      'home.rainNext': 'diese Stunde',
      'home.pressHigh': 'Hochdruck',
      'home.pressLow': 'Tiefdruck',
      'home.pressNormal': 'Normal',
      'home.pressRising': 'steigt bis morgen um {d} hPa',
      'home.pressFalling': 'fällt bis morgen um {d} hPa',
      'home.pressSteady': 'heute gleichbleibend',
      'home.noValue': 'keine Daten',
      'live.day': 'Tag {n} von {m}',
      'live.arrival': 'Anreisetag',
      'live.departure': 'Abreisetag',
      'live.until': 'Bis {time}',
      'live.since': 'Seit {time}',
      'live.short': 'Live',
      'ev.tabOpens': 'Ab {date}',
      'ev.tabNoCrystal': 'Nicht nötig',
      'ev.noCrystalBody': 'Die stündliche Vorhersage deckt jeden Tag von {event} ab: keine Kristallkugel nötig. Siehe den Tab Vorhersage.',
      'ev.tabSubForecast': 'Stunde für Stunde',
      'ev.tabSubCrystal': 'Typische Wochen',
      'ev.tabSubRadar': 'Regen live',
      'ev.tabSubMaps': 'ICON und mehr',
      'suit.outfit': 'Outfit anpassen',
      'lr.title.crystal_ball': 'Kristallkugel',
      'lr.title.super_crystal_ball': 'Klima',
      'lr.climateGate': 'Sie öffnet, sobald die Vorhersage den ersten Tag des Events erreicht. Geschätzt: jeder neue Lauf reicht etwas weiter. Bis dahin unten das Klima.',
      'lr.climateNote': 'So weit voraus sagt am meisten, wie diese Tage hier normalerweise sind.',
      'lr.climateHead': 'Wie sich diese Tage verändern',
      'lr.climateMore': 'Zum Klima',
      'lr.howOften': 'Wie oft, in den letzten Jahren',
      'lr.era.then': 'Damals',
      'lr.era.now': 'Heute',
      'lr.era.soon': 'Bis 2050',
      'lr.detail': 'Woche für Woche',
      'lr.disclaimer': 'Ein früher Blick. So weit voraus noch unsicher.',
      'lr.featShort': 'Ein früher Blick. So weit voraus noch unsicher.',
      'lr.slotsNote': 'Zeig auf einen Tag oder eine Kachel für mehr.',
      'lr.fsiTypical': 'FSI typisch',
      'lr.fsi': 'FSI',
      'lr.about': '≈{n}',
      'lr.fold.more': 'Mehr dazu',
      'lr.fold.moreHint': 'wie oft welcher Wert in früheren Jahren vorkam',
      'lr.fold.moreHintFull': 'wie oft welcher Wert vorkam, ein üblicher Tag, Woche für Woche',
      'lr.fold.moreHintClimate': 'wie sich diese Tage verändern',
      'lr.fold.moreHintClimateFull': 'wie sich diese Tage verändern, ein üblicher Tag',
      'lr.fold.thenHint': 'in Zahlen, und das Jahr hier auf einen Blick',
      'lr.fold.bigHint': 'die Wetterlagen über dem Atlantik',
      'lr.fold.bigHintFull': 'die Wetterlagen über dem Atlantik und die NAO',
      'lr.fold.howHint': 'woher die Zahlen kommen und wann die stündliche Vorhersage öffnet',
      'lr.opensWhy': 'Die stündliche Vorhersage öffnet, sobald sie den ersten Tag des Events erreicht. Das Datum ist geschätzt: Jeder neue Lauf reicht etwas weiter.',
      'lr.how': 'Wie das entsteht',
      'lr.temp': 'Temperatur',
      'lr.rain': 'Niederschlag',
      'lr.pressure': 'Luftdruck',
      'lr.during': 'Während des Events',
      'lr.index': 'Index',
      'lr.rainRow': 'Regen',
      'lr.typically': 'Typisch {label}',
      'tip.noForecast': 'Noch außerhalb der Vorhersage.',
      'tip.range': '{lo} bis {hi} über den Tag',
      'tip.tempRange': '{lo} bis {hi}',
      'tip.rainUpTo': 'bis {p}% Wahrscheinlichkeit',
      'tip.gusts': 'Böen',
      'tip.upTo': 'bis {v}',
      'tip.cloud': 'Bewölkung',
      'tip.best': 'Beste Stunde',
      'lr.tipTitle': 'Noch unsicher.',
      'lr.tipText': 'Die stündliche Vorhersage startet in {n} Tagen.',
      'lr.f.asPast': 'Wie in den Vorjahren',
      'lr.f.nearUsual': 'Etwa wie üblich',
      'lr.f.warmer.likely': 'Wahrscheinlich wärmer als üblich',
      'lr.f.warmer.lean': 'Eher wärmer als üblich',
      'lr.f.cooler.likely': 'Wahrscheinlich kühler als üblich',
      'lr.f.cooler.lean': 'Eher kühler als üblich',
      'lr.f.wetter.likely': 'Wahrscheinlich nasser als üblich',
      'lr.f.wetter.lean': 'Eher nasser als üblich',
      'lr.f.drier.likely': 'Wahrscheinlich trockener als üblich',
      'lr.f.drier.lean': 'Eher trockener als üblich',
      'lr.f.pressLow': 'Typisch tiefer als üblich',
      'lr.f.pressHigh': 'Typisch höher als üblich',
      'lr.f.wxUnsettled': 'Wechselhafter als üblich',
      'lr.f.wxSettled': 'Beständiger als üblich',
      'lr.f.wxUsual': 'Die übliche Mischung',
      'lr.opensIn': 'Stündliche Vorhersage öffnet in {t}',
      'lr.opensShortIn': 'Öffnet in {t}',
      'lr.opensSoon': 'Stündliche Vorhersage öffnet jeden Moment',
      'lr.opensShortSoon': 'Öffnet gleich',
      'lr.untilHourly': 'bis zur stündlichen Vorhersage',
      'lr.gateTitle': 'Die stündliche Vorhersage ist noch nicht offen',
      'lr.gateText': 'Sie öffnet, sobald die Vorhersage den ersten Tag des Events erreicht. Geschätzt: jeder neue Lauf reicht etwas weiter. Bis dahin unten die Kristallkugel.',
      'lr.u.d': '{n} Tagen',
      'lr.u.d1': '1 Tag',
      'lr.u.h': '{n} Std.',
      'lr.u.m': '{n} Min.',
      'lr.u.s': '{n} Sek.',
      'lr.weather': 'Wetter',
      'lr.wetShare': 'An {p}% der Tage nass',
      'lr.f.noOutlook': 'Noch kein Ausblick',
      'lr.f.high': 'Höchstwerte um {t}',
      'lr.f.wetDays': 'Regen an {p}% der Tage',
      'lr.countdown': 'Stündliche Vorhersage startet in {n} Tagen',
      'lr.countdownOne': 'Stündliche Vorhersage startet morgen',
      'lr.countdownBig': 'Tage bis zur stündlichen Vorhersage',
      'lr.legend': 'Kristallkugel',
      'lr.legendOutlook': 'Grober Wochenausblick (2 bis 4 Wochen voraus)',
      'lr.weekOne': 'Event-Woche',
      'lr.weekN': 'Woche {n}',
      'lr.weeksWhy': 'Ein früher Blick, Woche für Woche. So weit voraus noch unsicher.',
      'lr.weatherOutlook': 'Wetterausblick',
      'lr.f.roughNote': 'Ein früher Blick auf die Woche, noch unsicher',
      'lr.status': 'Kristallkugel',
      'lr.typicalYears': 'typisch, {from} bis {to}',
      /* Gaps filled 2026-12-21: keys that had only English. */
      'fsi.costsNone': 'keine',
      'parts.title': 'Was jede Stunde bestimmt hat',
      'parts.ringed': 'Eingekreist: hat die meisten Punkte gekostet',
      'parts.costsMost': 'kostet am meisten in {n} h',
      'chart.temperature': 'Temperatur',
      'now.chance': '{p} % Wahrscheinlichkeit',
      'ov.preview': 'Vorschau',
      'ov.previewNote': 'Zeigt die nächsten Tage am Veranstaltungsort. Die eigene Vorhersage startet am {date}.',
      'ev.previewNote': 'Vorschau: Bis {event} dauert es noch. Diese Seite zeigt die nächsten Tage in {place}, als ginge es heute los. Die eigene Vorhersage startet am {date}.',
      'home.trustYourCon': 'Deine Convention?',
      'home.trustYourMeet': 'Dein Furmeet?',
      'home.trustJoin': 'Hier mit drauf? Mach beim Projekt mit',
      'home.fsiReplay': 'Nochmal abspielen',
      'home.fsiCaptionNow': 'Gerade bei {event}: {score}, {label}.',
      'home.fsiCaptionPlain': 'Jeder Teil gewichtet, am Ende eine Zahl.',
      'home.aheadDaysToGo': 'Tage vorher',
      'home.aheadDayToGo': 'Tag vorher',
      'home.aheadTheDay': 'Der Tag',
      'home.aheadMark14': 'Die Eventseite öffnet, mit einem Ausblick auf die Wochen davor',
      'home.aheadMark10': 'Stunde für Stunde, jeder Tag bewertet',
      'home.aheadMark2Title': '2 Tage',
      'home.aheadMark2': 'Hochaufgelöste Modelle, alle paar Stunden neu gerechnet',
      'home.aheadMark0': 'Live-Werte, Warnungen und der Infokiosk',
      'home.mapLabel': 'Karte der Events',
      'home.mapCount': '{n} Events',
      'home.aheadClimateTitle': 'Klima',
      'home.aheadClimate': 'Jahre vorher: wie sich die Sommer am Veranstaltungsort verändert haben und wohin sie sich entwickeln',
      'home.aheadYears': 'Jahre',
      'home.aheadYearsToGo': 'vorher',
      'home.hoursDemo': 'ein Sommertag als Beispiel',
      'home.hoursTitle': 'Stunde für Stunde',
      'home.dayIndex': 'Index',
      'home.dayRain': 'Regen',
      'home.previewDays': 'Vorschau: die nächsten Tage in {place}',
      'home.hoursBody': 'Jede Stunde an jedem Tag bewertet: so weißt du, wann du in den Suit steigst und wann eine Pause dran ist.',
      'home.hoursCaption': 'Die nächsten 24 Stunden bei {event}.',
      'home.hoursParts': 'Jede Stunde ist das gewichtete Mittel ihrer vier Teile, außer Hitze oder Regen entscheiden allein. Eingekreist: der Teil, der die Stunde am meisten gekostet hat.',
      'home.fsiMore': 'Mehr zum Index',
      'theme.toDay': 'Zur Tagansicht wechseln',
      'theme.toNight': 'Zur Nachtansicht wechseln',
      'rail.top': 'Start',
      'rail.how': 'So geht’s',
      'rail.ahead': 'Zeitleiste',
      'rail.events': 'Events',
      'rail.run': 'Deine Con',
    },
  };

  const LANG_KEY = 'efw.lang';
  const UNIT_KEY = 'efw.unit';
  const CLOCK_KEY = 'efw.clock';
  const WIND_KEY = 'efw.wind';
  const RAIN_KEY = 'efw.rain';
  const ALLERGY_KEY = 'efw.allergy';

  const ALLERGIES = ['hazel', 'alder', 'birch', 'grasses', 'ragweed'];
  /* Every species an allergy can name (2026-12-13, app/allergy.py): DWD's
     five and CAMS's mugwort and olive. Several at once, kept as a list. */
  const ALL_ALLERGIES = ['hazel', 'alder', 'birch', 'grasses', 'mugwort', 'olive', 'ragweed'];
  const ALLERGIES_KEY = 'efw.allergies';

  /* Wind arrives in km/h and stays that way in the payload; this is only how it
     is written down. mph for the Americans, knots because a fair number of
     people read wind that way and neither of the other two means anything to
     them. The label is the unit's own name in both languages -- "km/h" is not
     translated anywhere it is spoken. */
  const WIND_UNITS = {
    kmh: { factor: 1, label: 'km/h' },
    mph: { factor: 0.621371, label: 'mph' },
    kn: { factor: 0.539957, label: 'kn' },
  };

  const params = new URLSearchParams(location.search);

  let forced = null;

  /* What a page itself prefers, between the address and this browser's own
     setting: the info kiosk's units as the event's admin set them, so every
     screen at a con shows the same without each being set by hand. */
  const preferred = {};

  function prefer(choices) {
    for (const key of ['units', 'wind', 'clock']) {
      if (choices && choices[key]) preferred[key] = String(choices[key]);
      else delete preferred[key];
    }
  }

  function force(lang) {
    if (STRINGS[lang]) forced = lang;
  }

  function getLang() {
    if (forced) return forced;
    const asked = params.get('lang');
    if (asked && STRINGS[asked]) return asked;
    const stored = localStorage.getItem(LANG_KEY);
    if (stored && STRINGS[stored]) return stored;
    return (navigator.language || 'en').toLowerCase().startsWith('de') ? 'de' : 'en';
  }

  function setLang(lang) {
    if (STRINGS[lang]) localStorage.setItem(LANG_KEY, lang);
    // A ?lang= in the address outranks the stored choice, so left in place it
    // made the switch do nothing at all. Picking a language means that one.
    if (params.has('lang')) {
      params.delete('lang');
      const query = params.toString();
      history.replaceState(null, '', `${location.pathname}${query ? `?${query}` : ''}`);
    }
  }

  function getUnit() {
    const asked = (params.get('units') || '').toUpperCase();
    if (asked === 'F' || asked === 'C') return asked;
    if (preferred.units === 'F' || preferred.units === 'C') return preferred.units;
    return localStorage.getItem(UNIT_KEY) === 'F' ? 'F' : 'C';
  }

  function setUnit(unit) {
    localStorage.setItem(UNIT_KEY, unit === 'F' ? 'F' : 'C');
  }

  function getWind() {
    const asked = (params.get('wind') || '').toLowerCase();
    if (WIND_UNITS[asked]) return asked;
    if (WIND_UNITS[preferred.wind]) return preferred.wind;
    const stored = localStorage.getItem(WIND_KEY);
    return WIND_UNITS[stored] ? stored : 'kmh';
  }

  function setWind(unit) {
    localStorage.setItem(WIND_KEY, WIND_UNITS[unit] ? unit : 'kmh');
  }

  /* Rain in millimetres or inches. Whoever reads °F gets inches until they say
     otherwise: the same people. */
  function getRain() {
    const asked = (params.get('rain') || '').toLowerCase();
    if (asked === 'mm' || asked === 'in') return asked;
    const stored = preferred.units ? '' : localStorage.getItem(RAIN_KEY);
    if (stored === 'mm' || stored === 'in') return stored;
    return getUnit() === 'F' ? 'in' : 'mm';
  }

  function setRain(unit) {
    localStorage.setItem(RAIN_KEY, unit === 'in' ? 'in' : 'mm');
  }

  function getClock() {
    const asked = params.get('clock');
    if (asked === '12' || asked === '24') return asked;
    if (preferred.clock === '12' || preferred.clock === '24') return preferred.clock;
    return localStorage.getItem(CLOCK_KEY) === '12' ? '12' : '24';
  }

  function setClock(clock) {
    localStorage.setItem(CLOCK_KEY, clock === '12' ? '12' : '24');
  }

  /** The chosen allergies, in the page's order: ?allergy=birch,grasses in
      the address, then the stored list, then the old single choice. */
  function getAllergies() {
    const pick = (text) => {
      const words = String(text || '').toLowerCase().split(/[\s,]+/);
      return ALL_ALLERGIES.filter((key) => words.includes(key));
    };
    if (params.has('allergy')) return pick(params.get('allergy'));
    const stored = localStorage.getItem(ALLERGIES_KEY);
    if (stored !== null) return pick(stored);
    return pick(localStorage.getItem(ALLERGY_KEY));
  }

  function setAllergies(list) {
    const chosen = ALL_ALLERGIES.filter((key) => (list || []).includes(key));
    localStorage.setItem(ALLERGIES_KEY, chosen.join(','));
    // The old single choice follows, for anything still reading it.
    const first = chosen.find((key) => ALLERGIES.includes(key));
    if (first) localStorage.setItem(ALLERGY_KEY, first);
    else localStorage.removeItem(ALLERGY_KEY);
    if (params.has('allergy')) {
      params.delete('allergy');
      const query = params.toString();
      history.replaceState(null, '', `${location.pathname}${query ? `?${query}` : ''}`);
    }
  }

  /** One species for the pollen map (DWD's five): the first chosen it has. */
  function getAllergy() {
    return getAllergies().find((key) => ALLERGIES.includes(key)) || '';
  }

  function setAllergy(allergy) {
    if (ALLERGIES.includes(allergy)) localStorage.setItem(ALLERGY_KEY, allergy);
    else localStorage.removeItem(ALLERGY_KEY); // "none" is the absence of a setting
    localStorage.setItem(ALLERGIES_KEY, ALLERGIES.includes(allergy) ? allergy : '');

    if (params.has('allergy')) {
      params.delete('allergy');
      const query = params.toString();
      history.replaceState(null, '', `${location.pathname}${query ? `?${query}` : ''}`);
    }
  }

  /* The clock the page tells time on: the place's, not the reader's
     (2026-11-29). Someone in Berlin reading the MFF page wants Chicago's
     hours. Before this, the day grid ran from Berlin midnight, which is 17:00
     in Chicago, so the first seven bars of every day were empty and the
     evening fell off onto the next day. '' is the reader's own clock. */
  let zone = '';

  function setZone(name) {
    try {
      if (name) new Intl.DateTimeFormat('en', { timeZone: name });
      zone = name || '';
    } catch (error) {
      zone = ''; // an unknown name: the reader's clock beats an exception
    }
  }

  const getZone = () => zone;

  /** `extra` with the page's zone added, unless it names its own. */
  function zoned(extra) {
    return zone && !(extra && extra.timeZone) ? { timeZone: zone, ...extra } : { ...extra };
  }

  const partsFormat = {};
  /** The wall clock in the page's zone at an instant: {y, m, d, h, min}. */
  function wall(at) {
    const key = zone || '-';
    if (!partsFormat[key]) {
      partsFormat[key] = new Intl.DateTimeFormat('en-US', zoned({
        year: 'numeric', month: 'numeric', day: 'numeric',
        hour: 'numeric', minute: 'numeric', hourCycle: 'h23',
      }));
    }
    const out = {};
    for (const part of partsFormat[key].formatToParts(new Date(at))) out[part.type] = Number(part.value);
    return { y: out.year, m: out.month, d: out.day, h: out.hour % 24, min: out.minute };
  }

  /** How far the page's wall clock is ahead of UTC at an instant, in ms. */
  function offsetAt(at) {
    const ms = new Date(at).getTime();
    const w = wall(ms);
    const asUtc = Date.UTC(w.y, w.m - 1, w.d, w.h, w.min);
    return asUtc - Math.floor(ms / 60000) * 60000;
  }

  /** The instant a YYYY-MM-DD day begins on the page's clock. */
  function dayBegins(iso) {
    const [y, m, d] = iso.split('-').map(Number);
    const naive = Date.UTC(y, m - 1, d);
    // Twice: the offset at the guess can differ from the one at the answer
    // when the clocks change that night.
    const first = naive - offsetAt(naive);
    return naive - offsetAt(first);
  }

  /** The hour of the day on the page's clock, 0-23. */
  const hourOf = (at) => wall(at).h;

  /** Time-of-day options honouring the clock preference, plus anything extra. */
  function clockOptions(extra) {
    const half = getClock() === '12';
    return zoned({
      // "09:00 PM" reads as a mistake; the 12-hour clock drops the padding.
      hour: half ? 'numeric' : '2-digit',
      minute: '2-digit',
      hour12: half,
      ...extra,
    });
  }

  /** A time of day, e.g. "21:00" or "9:00 pm". */
  function time(value, extra) {
    return new Date(value).toLocaleTimeString(locale(), clockOptions(extra));
  }

  /** A date and a time, for the footer and the model card. */
  function dateTime(value, extra) {
    return new Date(value).toLocaleString(locale(), clockOptions(extra));
  }

  /** A calendar date with no time of day.
      For a figure that covers a whole day -- the pollen forecast is a daily
      mean -- an hour on the label would be an invention, and "2 Aug, 02:00"
      reads as a measurement taken at two in the morning. */
  function dateOnly(value, extra) {
    return new Date(value).toLocaleDateString(locale(), {
      day: 'numeric',
      month: 'short',
      ...extra,
    });
  }

  /** Parse a bare YYYY-MM-DD as local noon.
      `new Date('2026-08-02')` is UTC midnight, which is still 1 August for any
      reader west of Greenwich -- the whole label would name the wrong day.
      Noon is far enough from either edge that no timezone or DST jump can move
      the date. */
  function dayStart(iso) {
    return typeof iso === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(iso)
      ? new Date(`${iso}T12:00:00`)
      : new Date(iso);
  }

  function T(key, vars) {
    const table = STRINGS[getLang()] || STRINGS.en;
    let value = table[key];
    if (value === undefined || value === null) value = STRINGS.en[key];
    if (value === undefined || value === null) value = key;
    if (vars) for (const [k, v] of Object.entries(vars)) value = value.replace(`{${k}}`, v);
    return value;
  }

  /** Convert a Celsius value for display, honouring the unit preference. */
  function temp(celsius, digits = 1) {
    if (celsius === null || celsius === undefined) return '-';
    const value = getUnit() === 'F' ? celsius * 1.8 + 32 : celsius;
    return `${value.toFixed(digits)} °${getUnit()}`;
  }

  /** Convert a km/h value for display, honouring the wind unit preference.
   *
   * Whole numbers throughout: the forecast does not know the wind to a tenth of
   * a mile an hour, and writing it that way would claim it did.
   */
  function wind(kmh, { unit = true } = {}) {
    if (kmh === null || kmh === undefined) return '-';
    const chosen = WIND_UNITS[getWind()] || WIND_UNITS.kmh;
    const value = Math.round(kmh * chosen.factor);
    return unit ? `${value} ${chosen.label}` : `${value}`;
  }

  /** The unit's own name, for a row that writes several numbers before it. */
  const windUnit = () => (WIND_UNITS[getWind()] || WIND_UNITS.kmh).label;

  const MM_PER_INCH = 25.4;
  const rainUnit = () => getRain();

  /** Millimetres for display, as "1.2 mm" or "0.05 in". A trace too small for
      two decimals of an inch is still rain, not zero. */
  function rain(mm, { unit = true } = {}) {
    if (mm === null || mm === undefined) return '–';
    let value;
    if (getRain() === 'in') {
      const inches = mm / MM_PER_INCH;
      value = inches > 0 && inches < 0.005 ? '<0.01' : inches.toFixed(2);
    } else {
      value = Number(mm).toFixed(1);
    }
    return unit ? `${value} ${getRain()}` : value;
  }

  /** Amounts inside a sentence the server wrote: "2.1 mm/h, 100% chance". */
  function rainText(text) {
    if (getRain() !== 'in' || !text) return text;
    return String(text).replace(/(\d+(?:[.,]\d+)?) mm\b/g, (all, mm) => rain(Number(mm.replace(',', '.'))));
  }

  /** Same, but without a space. for compact places like the day rows. */
  function tempShort(celsius) {
    if (celsius === null || celsius === undefined) return '-';
    const value = getUnit() === 'F' ? celsius * 1.8 + 32 : celsius;
    return `${Math.round(value)}°`;
  }

  /** A calendar date on the page's clock as the API names days, YYYY-MM-DD. */
  function localDate(at) {
    const pad = (n) => String(n).padStart(2, '0');
    const w = wall(at);
    return `${w.y}-${pad(w.m)}-${pad(w.d)}`;
  }

  /** Replace the text of every element carrying data-i18n. */
  function apply(root = document) {
    for (const el of root.querySelectorAll('[data-i18n]')) {
      el.textContent = T(el.dataset.i18n);
    }
    document.documentElement.lang = getLang();
  }

  const locale = () => (getLang() === 'de' ? 'de-DE' : 'en-GB');

  return {
    T,
    apply,
    force,
    getLang,
    setLang,
    getUnit,
    setUnit,
    prefer,
    getClock,
    setClock,
    getWind,
    setWind,
    getRain,
    setRain,
    rain,
    rainUnit,
    rainText,
    getAllergy,
    setAllergy,
    getAllergies,
    setAllergies,
    ALLERGIES,
    ALL_ALLERGIES,
    temp,
    wind,
    windUnit,
    tempShort,
    time,
    dateOnly,
    dayStart,
    localDate,
    setZone,
    getZone,
    zoned,
    wall,
    offsetAt,
    dayBegins,
    hourOf,
    dateTime,
    locale,
  };
})();
