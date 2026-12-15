// =========================================================================
// PUNJAB AGRO-HYDROLOGICAL & ATMOSPHERIC SYSTEMS MONITOR (2010–2025)
// Multi-sensor Google Earth Engine App & CSV Batch Export Pipeline
// =========================================================================

var startDate = '2010-01-01';
var endDate = '2025-12-31';
var numYears = 16; // 2010 through 2025 inclusive
var exportFolder = 'Punjab_Agro_Hydrology_Exports';

// --- 1. ADMINISTRATIVE BOUNDARIES ---
var punjab = ee.FeatureCollection('FAO/GAUL/2015/level1')
  .filter(ee.Filter.eq('ADM1_NAME', 'Punjab'))
  .filter(ee.Filter.eq('ADM0_NAME', 'India'));

// Simplified geometry accelerates live chart rendering in public GEE Apps
var punjabSimple = punjab.geometry().simplify(5000);

// District-level boundaries for sub-state spatial analysis
var punjabDistricts = ee.FeatureCollection('FAO/GAUL/2015/level2')
  .filter(ee.Filter.eq('ADM1_NAME', 'Punjab'))
  .filter(ee.Filter.eq('ADM0_NAME', 'India'));

var districtOutlines = ee.Image().byte().paint({
  featureCollection: punjabDistricts,
  color: 1,
  width: 1
});

Map.setOptions('HYBRID');
Map.centerObject(punjab, 7);

// --- 2. SATELLITE LAYERS ---

// A. GRACE / GRACE-FO Groundwater Mass Anomaly (2010–2025 Mean)
var graceCollection = ee.ImageCollection('NASA/GRACE/MASS_GRIDS_V04/MASCON_CRI')
  .filterBounds(punjab)
  .filterDate(startDate, endDate)
  .select('lwe_thickness');

var graceMean = graceCollection.mean().clip(punjab);
Map.addLayer(
  graceMean,
  {min: -55, max: 0, palette: ['#67000d', '#cb181d', '#fb6a4a', '#fcbba1', '#f7fbff']},
  '1. GRACE Groundwater Anomaly (Mean cm, 2010–2025)',
  true
);

// B. MODIS Evapotranspiration (Crop Water Demand, mm per 8-day composite)
var modisET = ee.ImageCollection('MODIS/061/MOD16A2')
  .filterBounds(punjab)
  .filterDate(startDate, endDate)
  .select('ET')
  .mean()
  .multiply(0.1) // Official MOD16A2 scale factor
  .clip(punjab);

Map.addLayer(
  modisET,
  {min: 0, max: 30, palette: ['#f5e4a9', '#f4a582', '#f46d43', '#d53e4f', '#9e0142']},
  '2. MODIS Evapotranspiration (mm / 8-day)',
  false
);

// C. MODIS NDVI (Vegetation Density)
var modisNDVI = ee.ImageCollection('MODIS/061/MOD13Q1')
  .filterBounds(punjab)
  .filterDate(startDate, endDate)
  .select('NDVI')
  .mean()
  .multiply(0.0001) // Official MOD13Q1 scale factor
  .clip(punjab);

var ndviVis = {
  min: 0.0, max: 0.8,
  palette: [
    'FFFFFF', 'CE7E45', 'DF923D', 'F1B555', 'FCD163', '99B718',
    '74A901', '66A000', '529400', '3E8601', '207401', '056201',
    '004C00', '023B01', '012E01', '011D01', '011301'
  ]
};
Map.addLayer(modisNDVI, ndviVis, '3. MODIS NDVI (Vegetation Health)', false);

// D. CHIRPS Mean Annual Precipitation (mm/year)
var chirpsCollection = ee.ImageCollection('UCSB-CHG/CHIRPS/PENTAD')
  .filterBounds(punjab)
  .filterDate(startDate, endDate)
  .select('precipitation');

var chirpsAnnualMean = chirpsCollection.sum().divide(numYears).clip(punjab);
Map.addLayer(
  chirpsAnnualMean,
  {min: 300, max: 1200, palette: ['#ffffcc', '#a1dab4', '#41b6c4', '#2c7fb8', '#253494']},
  '4. CHIRPS Mean Annual Rainfall (mm/yr)',
  false
);

// E. FIRMS Cumulative Active Fire Detections (2010–2025)
var firmsFires = ee.ImageCollection('FIRMS')
  .filterBounds(punjab)
  .filterDate(startDate, endDate)
  .select('T21')
  .count()
  .clip(punjab);

Map.addLayer(
  firmsFires,
  {min: 0, max: 50, palette: ['black', 'maroon', 'red', 'orange', 'yellow', 'white']},
  '5. FIRMS Fire Detection Count (2010–2025)',
  false
);

// Overlay district outlines on top
Map.addLayer(districtOutlines, {palette: ['#111111']}, 'Punjab District Boundaries', true);

// --- 3. INTERACTIVE SIDEBAR UI (RENDERED IN PUBLIC GEE APP) ---
var panel = ui.Panel({
  style: {
    width: '410px',
    padding: '14px',
    backgroundColor: '#12161f'
  }
});

var title = ui.Label({
  value: 'Punjab Agro-Hydrology Monitor (2010–2025)',
  style: {
    fontSize: '18px',
    fontWeight: 'bold',
    color: '#ffffff',
    backgroundColor: '#12161f',
    margin: '0 0 6px 0'
  }
});

var subtitle = ui.Label({
  value: 'Multi-sensor Earth Engine pipeline tracking groundwater depletion (NASA GRACE/GRACE-FO), rainfall supply (CHIRPS), crop water demand (MODIS ET/NDVI), and crop residue burning (FIRMS). Use the Layers menu on the map to inspect individual variables.',
  style: {
    fontSize: '12px',
    color: '#cbd5e1',
    backgroundColor: '#12161f',
    margin: '0 0 12px 0'
  }
});

// Chart 1: GRACE Groundwater Time Series
var waterChart = ui.Chart.image.series({
  imageCollection: graceCollection,
  region: punjabSimple,
  reducer: ee.Reducer.mean(),
  scale: 55660, // Native grid resolution for GRACE V04 Mascon
  xProperty: 'system:time_start'
}).setOptions({
  title: 'Groundwater Mass Anomaly (GRACE / GRACE-FO)',
  vAxis: {title: 'Liquid Water Equivalent (cm)', textStyle: {bold: true}},
  hAxis: {title: 'Year', format: 'YYYY'},
  lineWidth: 2.5,
  colors: ['#d73027'],
  legend: {position: 'none'},
  curveType: 'function'
});

// Chart 2: CHIRPS Pentad Precipitation Time Series
var precipChart = ui.Chart.image.series({
  imageCollection: chirpsCollection,
  region: punjabSimple,
  reducer: ee.Reducer.mean(),
  scale: 5566,
  xProperty: 'system:time_start'
}).setOptions({
  title: '5-Day (Pentad) Precipitation Supply (CHIRPS)',
  vAxis: {title: '5-Day Rainfall (mm)', textStyle: {bold: true}},
  hAxis: {title: 'Year', format: 'YYYY'},
  lineWidth: 1,
  colors: ['#2c7fb8'],
  legend: {position: 'none'}
});

var footerNote = ui.Label({
  value: 'Note: The 2017–2018 linear segment in the GRACE chart reflects the orbital transition gap between GRACE and GRACE-FO. Sources: NASA JPL Mascon V04, MODIS 061, UCSB CHIRPS, NASA FIRMS, FAO GAUL.',
  style: {
    fontSize: '11px',
    color: '#94a3b8',
    backgroundColor: '#12161f',
    margin: '10px 0 0 0'
  }
});

panel.add(title);
panel.add(subtitle);
panel.add(waterChart);
panel.add(precipChart);
panel.add(footerNote);

ui.root.insert(0, panel);

// --- 4. BATCH EXPORTS TO GOOGLE DRIVE (CODE EDITOR "TASKS" TAB) ---
// Automatically ignored when running as a published public GEE App.

// Export 1: Weekly Winter MODIS AOD (Oct–Dec, 2010–2025)
var aodTimeSeries = ee.ImageCollection('MODIS/061/MCD19A2_GRANULES')
  .filterBounds(punjab)
  .filterDate(startDate, endDate)
  .select('Optical_Depth_047');

var years = ee.List.sequence(2010, 2025);
var startDays = ee.List.sequence(274, 358, 7);

var weeklyAODFeatures = ee.FeatureCollection(
  years.map(function(y) {
    return startDays.map(function(d) {
      var start = ee.Date.fromYMD(y, 1, 1).advance(ee.Number(d).subtract(1), 'day');
      var end = start.advance(7, 'day');
      var filtered = aodTimeSeries.filterDate(start, end);

      return ee.Algorithms.If(
        filtered.size().gt(0),
        ee.Feature(null, {
          'WeekStr': start.format('YYYY-MM-dd'),
          'Year': y,
          'AOD_047': filtered.mean().multiply(0.001).reduceRegion({
            reducer: ee.Reducer.mean(),
            geometry: punjabSimple,
            scale: 10000,
            maxPixels: 1e13
          }).get('Optical_Depth_047')
        }),
        ee.Feature(null, {'WeekStr': 'empty', 'Year': y, 'AOD_047': null})
      );
    });
  }).flatten()
).filter(ee.Filter.neq('WeekStr', 'empty'));

Export.table.toDrive({
  collection: weeklyAODFeatures,
  description: 'Punjab_Weekly_Smog_AOD_2010_2025',
  folder: exportFolder,
  fileFormat: 'CSV'
});

// Export 2: GRACE Monthly Groundwater Anomaly CSV
var graceFeatures = graceCollection.map(function(img) {
  var val = img.reduceRegion({
    reducer: ee.Reducer.mean(),
    geometry: punjabSimple,
    scale: 55660,
    maxPixels: 1e13
  }).get('lwe_thickness');
  return ee.Feature(null, {
    'Date': img.date().format('YYYY-MM-dd'),
    'LWE_cm': val
  });
});

Export.table.toDrive({
  collection: graceFeatures,
  description: 'Punjab_GRACE_Groundwater_2010_2025',
  folder: exportFolder,
  fileFormat: 'CSV'
});

// Export 3: CHIRPS Annual Total Rainfall CSV
var annualRainFeatures = ee.FeatureCollection(
  years.map(function(y) {
    var yrSum = chirpsCollection
      .filter(ee.Filter.calendarRange(y, y, 'year'))
      .sum();
    var val = yrSum.reduceRegion({
      reducer: ee.Reducer.mean(),
      geometry: punjabSimple,
      scale: 5566,
      maxPixels: 1e13
    }).get('precipitation');
    return ee.Feature(null, {
      'Year': y,
      'Annual_Rainfall_mm': val
    });
  })
);

Export.table.toDrive({
  collection: annualRainFeatures,
  description: 'Punjab_CHIRPS_Annual_Rainfall_2010_2025',
  folder: exportFolder,
  fileFormat: 'CSV'
});
// =========================================================================
// DISTRICT-LEVEL POLICY TARGETING EXPORT (FAO/GAUL level2)
// Computes multi-year mean MODIS ET, cumulative FIRMS fires, and GRACE trend
// =========================================================================

var startDate = '2010-01-01';
var endDate = '2025-12-31';
var exportFolder = 'Punjab_Agro_Hydrology_Exports';

var punjabDistricts = ee.FeatureCollection('FAO/GAUL/2015/level2')
  .filter(ee.Filter.eq('ADM1_NAME', 'Punjab'))
  .filter(ee.Filter.eq('ADM0_NAME', 'India'));

// 1. Mean 8-day MODIS Evapotranspiration (mm)
var meanET = ee.ImageCollection('MODIS/061/MOD16A2')
  .filterBounds(punjabDistricts)
  .filterDate(startDate, endDate)
  .select('ET')
  .mean()
  .multiply(0.1);

// 2. Cumulative FIRMS Active Fires (2010-2025)
var totalFires = ee.ImageCollection('FIRMS')
  .filterBounds(punjabDistricts)
  .filterDate(startDate, endDate)
  .select('T21')
  .count();

// 3. Post-2017 vs Pre-2017 GRACE Shift (cm)
var gracePre = ee.ImageCollection('NASA/GRACE/MASS_GRIDS_V04/MASCON_CRI')
  .filterDate('2010-01-01', '2017-06-30')
  .select('lwe_thickness')
  .mean();

var gracePost = ee.ImageCollection('NASA/GRACE/MASS_GRIDS_V04/MASCON_CRI')
  .filterDate('2018-06-01', '2025-12-31')
  .select('lwe_thickness')
  .mean();

var graceShift = gracePost.subtract(gracePre).rename('GRACE_Shift_cm');

// Combine bands and reduce by district
var combinedStack = meanET.rename('Mean_ET_mm')
  .addBands(totalFires.rename('Total_FIRMS_Fires'))
  .addBands(graceShift);

var districtStats = combinedStack.reduceRegions({
  collection: punjabDistricts,
  reducer: ee.Reducer.mean(),
  scale: 1000
}).map(function(feat) {
  return ee.Feature(null, {
    'District': feat.get('ADM2_NAME'),
    'Mean_ET_mm': feat.get('Mean_ET_mm'),
    'Total_FIRMS_Fires': feat.get('Total_FIRMS_Fires'),
    'GRACE_Shift_cm': feat.get('GRACE_Shift_cm')
  });
});

Export.table.toDrive({
  collection: districtStats,
  description: 'Punjab_District_Policy_Metrics_2010_2025',
  folder: exportFolder,
  fileFormat: 'CSV'
});
