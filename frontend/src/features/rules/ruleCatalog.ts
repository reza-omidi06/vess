export const ruleCategories = {
  perimeter: 'حفاظت پیرامونی',
  scene: 'اشیا و سلامت تصویر',
  people: 'افراد و چهره',
  business: 'جمعیت و تردد',
  traffic: 'خودرو و ترافیک',
  safety: 'ایمنی و رفتار',
  audio: 'تحلیل صوت',
  advanced: 'فراداده و جست‌وجو',
} as const

export type RuleCategory = keyof typeof ruleCategories

export type RuleTemplate = {
  id: string
  label: string
  labelEn: string
  category: RuleCategory
  kind: 'motion' | 'tripwire' | 'offline' | 'object_change' | 'external'
  purpose: 'alert' | 'report' | 'workflow'
  aliases?: readonly string[]
}

const localTemplates: readonly RuleTemplate[] = [
  { id: 'motion', label: 'حرکت در محدوده', labelEn: 'Motion in an area', category: 'perimeter', kind: 'motion', purpose: 'alert' },
  { id: 'tripwire', label: 'عبور از خط', labelEn: 'Crossing a line', category: 'perimeter', kind: 'tripwire', purpose: 'alert', aliases: ['Tripwire'] },
  { id: 'object_change', label: 'جابه‌جایی یا برداشتن شیء', labelEn: 'Object moved or removed', category: 'scene', kind: 'object_change', purpose: 'alert' },
  { id: 'offline', label: 'قطع تصویر', labelEn: 'Video loss', category: 'scene', kind: 'offline', purpose: 'alert' },
]

type ExternalTemplate = readonly [
  id: string, label: string, labelEn: string,
  purpose?: RuleTemplate['purpose'], aliases?: readonly string[],
]

function externalTemplates(category: RuleCategory, entries: readonly ExternalTemplate[]): RuleTemplate[] {
  return entries.map(([id, label, labelEn, purpose = 'alert', aliases]) => ({
    id, label, labelEn, category, purpose, aliases, kind: 'external',
  }))
}

export const ruleTemplates: readonly RuleTemplate[] = [
  ...localTemplates,
  ...externalTemplates('perimeter', [
    ['smart-motion', 'تشخیص هوشمند حرکت', 'Smart Motion Detection', 'alert', ['Motion Detection 2.0', 'SMD Plus', 'Ultra Motion Detection', 'AI-VMD', 'IMD']],
    ['native-tripwire', 'عبور از خط با تحلیل دستگاه', 'Device Line Crossing', 'alert', ['Tripwire Detection', 'Cross Line Detection']],
    ['intrusion', 'نفوذ به محدوده', 'Intrusion Detection', 'alert', ['Virtual Fence', 'Perimeter Defender', 'Sterile Area', 'Restricted Zone Detection']],
    ['enter-area', 'ورود به محدوده', 'Region Entrance', 'alert', ['Enter Area', 'Region Entering']],
    ['leave-area', 'خروج از محدوده', 'Region Exit', 'alert', ['Leave Area', 'Region Exiting']],
    ['loitering', 'پرسه‌زنی یا ماندن بیش از حد', 'Loitering / Time in Area', 'alert', ['Stay Detection']],
    ['multi-line', 'عبور از چند خط', 'Multi-Line Crossing', 'alert', ['Double Tripwire']],
    ['wrong-direction', 'حرکت در جهت غیرمجاز', 'Wrong Direction Detection', 'alert', ['Counter Flow', 'Directional Detection']],
    ['object-classification', 'طبقه‌بندی اهداف', 'Object Classification', 'workflow', ['Human/Vehicle Classification']],
    ['human', 'تشخیص انسان', 'Human Detection'],
    ['vehicle', 'تشخیص خودرو', 'Vehicle Detection'],
    ['animal', 'تشخیص حیوانات', 'Animal Detection'],
    ['target-filter', 'فیلتر اهداف', 'Target Filtering', 'workflow'],
    ['speed', 'تشخیص سرعت هدف', 'Speed Detection', 'alert', ['Speed Monitor', 'Fast Moving']],
    ['object-in-area', 'وجود هدف در محدوده', 'Object in Area'],
  ]),
  ...externalTemplates('scene', [
    ['abandoned', 'شیء رهاشده', 'Unattended Object Detection', 'alert', ['Abandoned Object', 'Unattended Baggage', 'Object Left', 'Object Abandon']],
    ['removed', 'برداشته‌شدن یا مفقودی شیء', 'Object Removal Detection', 'alert', ['Missing Object', 'Object Missing', 'Object Removed']],
    ['object-count', 'شمارش اشیا', 'Object Counting', 'report', ['Crossline Counting', 'Target Counting']],
    ['tracking', 'ردیابی هدف', 'Object Tracking', 'workflow'],
    ['auto-tracking', 'تعقیب خودکار دوربین', 'Auto Tracking', 'workflow', ['Smart Tracking']],
    ['multi-tracking', 'ردیابی چند هدف', 'Multi-Target Tracking', 'workflow'],
    ['scene-change', 'تغییر صحنه', 'Scene Change Detection'],
    ['tampering', 'دستکاری دوربین', 'Camera Tampering', 'alert', ['Video Tampering']],
    ['defocus', 'خارج‌شدن تصویر از فوکوس', 'Defocus Detection', 'alert', ['Video Blur']],
    ['video-loss', 'قطع سیگنال تصویر', 'Video Loss Detection'],
    ['image-freeze', 'ثابت‌ماندن غیرعادی تصویر', 'Image Freeze Detection'],
    ['obstruction', 'پوشانده‌شدن لنز', 'Camera Obstruction', 'alert', ['Camera Masking']],
    ['image-quality', 'اختلال کیفیت تصویر', 'Image Quality Detection', 'alert', ['Video Abnormal', 'Image Health Analytics']],
  ]),
  ...externalTemplates('people', [
    ['face-detection', 'تشخیص چهره', 'Face Detection'],
    ['face-capture', 'ثبت تصویر چهره', 'Face Capture', 'workflow'],
    ['face-recognition', 'شناسایی چهره', 'Face Recognition'],
    ['face-comparison', 'مقایسه چهره با فهرست ثبت‌شده', 'Face Comparison / Watchlist Match'],
    ['face-attributes', 'استخراج ویژگی‌های چهره', 'Face Attribute Analysis', 'workflow'],
    ['face-quality', 'ارزیابی کیفیت تصویر چهره', 'Face Quality Assessment', 'workflow'],
    ['human-attributes', 'استخراج ویژگی‌های ظاهری افراد', 'Human Attribute Analysis', 'workflow'],
    ['clothing-color', 'تشخیص رنگ لباس', 'Clothing Color Detection', 'workflow'],
    ['hat', 'تشخیص کلاه', 'Hat Detection'],
    ['mask', 'تشخیص ماسک', 'Mask Detection'],
    ['glasses', 'تشخیص عینک', 'Glasses Detection', 'workflow'],
    ['person-reid', 'تطبیق دوباره افراد', 'Person Re-identification (Re-ID)', 'workflow'],
  ]),
  ...externalTemplates('business', [
    ['people-count', 'شمارش افراد', 'People Counting', 'report', ['People Flow Counting']],
    ['bidirectional-count', 'شمارش ورود و خروج', 'Bidirectional Counting', 'report'],
    ['crowd-density', 'تراکم جمعیت', 'Crowd Density Detection'],
    ['crowd', 'تجمع افراد', 'Crowd Gathering Detection', 'alert', ['Crowd Detection', 'People Gathering']],
    ['heatmap', 'نقشه حرارتی تردد', 'Activity Heat Map', 'report'],
    ['queue', 'مدیریت صف', 'Queue Management', 'report'],
    ['queue-length', 'هشدار طول صف', 'Queue Length Detection'],
    ['waiting-time', 'گزارش زمان انتظار', 'Waiting Time Analysis', 'report'],
    ['queue-wait-alarm', 'هشدار زمان انتظار صف', 'Queue Wait Time Alarm'],
    ['occupancy', 'شمارش افراد حاضر در محدوده', 'Occupancy Counting', 'report'],
    ['occupancy-alarm', 'هشدار تعداد افراد حاضر', 'Occupancy Threshold'],
    ['space-use', 'تحلیل میزان استفاده از فضا', 'Space Utilization', 'report'],
    ['dwell-time', 'تحلیل مدت توقف', 'Dwell Time Analysis', 'report'],
    ['flow', 'تحلیل جریان حرکت افراد', 'People Flow Analysis', 'report', ['IVA Flow']],
    ['customer-traffic', 'تحلیل تردد مشتریان', 'Customer Traffic Analysis', 'report'],
    ['demographics', 'آمار جمعیت‌شناختی', 'Demographic Statistics', 'report'],
    ['tailgating', 'ورود غیرمجاز پشت سر فرد دیگر', 'Tailgating Detection'],
  ]),
  ...externalTemplates('traffic', [
    ['anpr', 'پلاک‌خوانی خودکار', 'Automatic License Plate Recognition', 'workflow', ['ANPR', 'LPR', 'ALPR', 'License Plate Verifier']],
    ['plate-match', 'هشدار تطبیق پلاک با فهرست', 'License Plate Watchlist Match'],
    ['vehicle-count', 'شمارش خودرو', 'Vehicle Counting', 'report'],
    ['vehicle-class', 'تشخیص نوع خودرو', 'Vehicle Classification', 'workflow'],
    ['vehicle-color', 'تشخیص رنگ خودرو', 'Vehicle Color Recognition', 'workflow'],
    ['vehicle-brand', 'تشخیص برند خودرو', 'Vehicle Brand Recognition', 'workflow'],
    ['vehicle-model', 'تشخیص مدل خودرو', 'Vehicle Model Recognition', 'workflow'],
    ['illegal-parking', 'توقف در محدوده غیرمجاز', 'Illegal Parking Detection', 'alert', ['Parking Violation', 'Parking Detection']],
    ['traffic-flow', 'تحلیل جریان ترافیک', 'Traffic Flow Analysis', 'report', ['Traffic Monitoring']],
    ['congestion', 'ازدحام ترافیکی', 'Traffic Congestion Detection'],
    ['wrong-way', 'رانندگی خلاف جهت', 'Wrong-Way Driving'],
    ['red-light', 'عبور از چراغ قرمز', 'Red Light Violation'],
    ['lane-violation', 'تخلف در خط حرکت', 'Lane Violation Detection'],
    ['parking-occupancy', 'تشخیص اشغال جای پارک', 'Parking Occupancy', 'report', ['Parking Space Management']],
    ['seat-belt', 'تشخیص کمربند ایمنی', 'Seat Belt Detection'],
    ['driver-phone', 'استفاده راننده از تلفن همراه', 'Driver Phone Usage Detection'],
    ['nonmotor', 'تشخیص وسیله نقلیه غیرموتوری', 'Non-Motor Vehicle Detection'],
  ]),
  ...externalTemplates('safety', [
    ['fall', 'لغزش یا زمین‌خوردن', 'Fall Detection', 'alert', ['Slip and Fall Detection']],
    ['fight', 'درگیری فیزیکی', 'Fighting Detection', 'alert', ['Violence Detection']],
    ['running', 'تشخیص دویدن', 'Running Detection'],
    ['unusual-behavior', 'رفتار غیرعادی', 'Abnormal Behavior Detection', 'alert', ['Unusual Activity Detection', 'UAD']],
    ['ppe', 'تجهیزات حفاظت فردی', 'PPE Detection'],
    ['helmet', 'تشخیص کلاه ایمنی', 'Safety Helmet Detection', 'alert', ['Hard Hat Detection']],
    ['vest', 'تشخیص جلیقه ایمنی', 'Safety Vest Detection'],
    ['smoking', 'تشخیص استعمال سیگار', 'Smoking Detection'],
    ['phone-call', 'تشخیص استفاده از تلفن', 'Phone Call Detection'],
    ['fire', 'تشخیص آتش', 'Fire Detection'],
    ['smoke', 'تشخیص دود', 'Smoke Detection'],
    ['high-temp', 'دمای بالاتر از آستانه', 'High Temperature Detection'],
    ['temp-anomaly', 'ناهنجاری دما', 'Temperature Anomaly'],
    ['workstation-absence', 'عدم حضور در محل خدمت', 'Workstation Absence', 'alert', ['On Duty Detection']],
    ['water-level', 'سطح آب', 'Water Level Detection'],
    ['package-delivery', 'تشخیص مرسوله', 'Package Detection'],
  ]),
  ...externalTemplates('audio', [
    ['audio-exception', 'صدای غیرعادی یا قطع صدا', 'Audio Exception Detection', 'alert', ['Audio Abnormal']],
    ['sound-increase', 'افزایش ناگهانی صدا', 'Sudden Sound Increase'],
    ['sound-decrease', 'کاهش ناگهانی صدا', 'Sudden Sound Decrease'],
    ['scream', 'تشخیص فریاد', 'Scream Detection'],
    ['glass-break', 'تشخیص صدای شکستن شیشه', 'Glass Break Detection'],
    ['gunshot', 'تشخیص صدای تیراندازی', 'Gunshot Detection'],
    ['sound-class', 'طبقه‌بندی صدا', 'Sound Classification'],
    ['explosion-sound', 'تشخیص صدای انفجار', 'Explosion Sound Detection'],
  ]),
  ...externalTemplates('advanced', [
    ['metadata', 'فراداده تحلیلی', 'AI Video Metadata', 'workflow', ['Scene Metadata', 'Video Metadata', 'Dual-VCA']],
    ['smart-search', 'جست‌وجوی تحلیلی تصاویر ضبط‌شده', 'Smart Search', 'workflow', ['Smart Playback', 'VCA Search', 'Forensic Search', 'Early Warning Search']],
    ['attribute-search', 'جست‌وجو با ویژگی‌های هدف', 'Attribute Search', 'workflow'],
    ['target-search', 'جست‌وجوی هدف انتخاب‌شده', 'Target Search', 'workflow', ['AcuSearch', 'AcuPick']],
    ['appearance-search', 'جست‌وجو با شباهت ظاهری', 'Appearance Search', 'workflow', ['Similarity Search']],
    ['language-search', 'جست‌وجو با زبان طبیعی', 'Natural Language Search', 'workflow'],
    ['synopsis', 'خلاصه‌سازی تصاویر ضبط‌شده', 'Video Synopsis', 'workflow'],
    ['event-class', 'طبقه‌بندی رویدادهای تصویری', 'AI Event Classification', 'workflow'],
    ['multi-object', 'تشخیص هم‌زمان چند هدف', 'Multi-Object Detection', 'alert', ['Multi-Target-Type Detection']],
    ['custom-model', 'مدل تحلیلی سفارشی', 'Custom AI Models', 'workflow'],
    ['cross-camera', 'ردیابی هدف بین دوربین‌ها', 'Cross-Camera Tracking', 'workflow'],
    ['pose', 'تخمین وضعیت بدن', 'Pose Estimation', 'workflow'],
    ['anomaly', 'تشخیص ناهنجاری صحنه', 'Anomaly Detection'],
    ['privacy', 'پوشاندن هوشمند بخش‌های حساس', 'AI Privacy Masking', 'workflow', ['Live Privacy Shield', 'AI Privacy Guard']],
    ['trajectory', 'مسیر حرکت هدف', 'Object Trajectory', 'workflow'],
    ['object-direction', 'جهت حرکت هدف', 'Object Direction', 'workflow'],
    ['object-size', 'اندازه هدف', 'Object Size', 'workflow'],
    ['object-color', 'رنگ هدف', 'Object Color', 'workflow'],
    ['geolocation', 'مختصات مکانی هدف', 'Geolocation Metadata', 'workflow'],
    ['stereo', 'تحلیل استریوی تصویر', 'Stereo Analysis', 'workflow'],
    ['best-shot', 'انتخاب بهترین تصویر هدف', 'Best Shot', 'workflow', ['BestShot']],
  ]),
]

export type RuleDocumentation = { label: string; url: string }

export type RuleBrand = {
  id: string
  label: string
  aliases: readonly string[]
  documentation?: string
  documentationLinks?: readonly RuleDocumentation[]
  note?: string
}

type BrandSource = RuleDocumentation & { templates: readonly string[] }
type CatalogBrand = RuleBrand & { sources: readonly BrandSource[] }

function reference(label: string, url: string): RuleDocumentation {
  return { label, url }
}

function source(label: string, url: string, templateIds: string): BrandSource {
  return { label, url, templates: templateIds.split(' ') }
}

function brand(
  id: string,
  label: string,
  aliases: readonly string[],
  sources: readonly BrandSource[],
  references: readonly RuleDocumentation[] = [],
  note?: string,
): CatalogBrand {
  const documentationLinks = [...sources.map(({ label, url }) => ({ label, url })), ...references]
  return { id, label, aliases, sources, documentation: documentationLinks[0]?.url, documentationLinks, note }
}

const onvifReferences = [
  reference('ONVIF Profile M', 'https://www.onvif.org/profiles/profile-m/'),
  reference('ONVIF Profile T', 'https://www.onvif.org/profiles/profile-t/'),
  reference('ONVIF Specifications', 'https://www.onvif.org/profiles/specifications/'),
]

const catalogBrands: readonly CatalogBrand[] = [
  brand('generic', 'عمومی / برند نامشخص', ['Generic', 'Unknown'], [], onvifReferences,
    'قانون‌های نرم‌افزاری را می‌توان برای دوربین متصل به PersianSecure تعریف کرد.'),
  brand('industry', 'همه قابلیت‌های VCA', [], [], onvifReferences,
    'این فهرست مرجع صنعت است. برای مثال مستند و بررسی سازگاری، برند و مدل دستگاه را بررسی کنید.'),
  brand('hikvision', 'هایک‌ویژن (Hikvision)', ['Hikvision', 'Hangzhou Hikvision', 'هایک ویژن'], [
    source('Network Camera User Manual', 'https://assets.hikvision.com/prd/public/all/doc/m000165121/UD39407B_Network-Camera_User-Manual_G5-Web5.0_20241014.PDF', 'target-search metadata face-capture multi-object'),
    source('DeepinView iDS-2CD7A86G2/LM-IZHS(Y)', 'https://securitylab.hikvision.com/en/products/IP-Products/Network-Cameras/DeepinView-Series/ids-2cd7a86g2-lm-izhs-y-/', 'smart-motion native-tripwire intrusion enter-area leave-area object-classification target-filter abandoned removed loitering crowd speed illegal-parking tampering scene-change image-quality defocus audio-exception anpr vehicle-class vehicle-brand vehicle-color'),
    source('HikCentral Supported Triggering Events', 'https://enpinfo.hikvision.com/hkwsen/unzip/20250213151158_56196_doc/GUID-6696FE58-29E3-4573-805F-C9E50104518F.html', 'plate-match face-detection face-recognition face-comparison queue-length queue-wait-alarm crowd-density fire smoke high-temp temp-anomaly wrong-direction'),
    source('Audio Exception Detection', 'https://enpinfo.hikvision.com/hkwsen/unzip/20230410194813_20373_doc/GUID-05CA5F94-7176-4B08-8428-B423785C80EA.html', 'sound-increase sound-decrease'),
    source('HikCentral Analysis Groups', 'https://enpinfo.hikvision.com/hkwsen/unzip/20250423135944_00464_doc/GUID-4162B9F5-9B87-4093-AC2B-815942AEBDCD.html', 'people-count heatmap queue'),
  ], [
    reference('Hikvision Network Video Recorder User Manual V5.04.000', 'https://assets.hikvision.com/prd/public/all/doc/m000065342/UD39811B-A_Network-Video-Recorder_User-Manual_V5.04.000_20250418.pdf'),
    reference('AcuSense NVR User Manual', 'https://www.hikvision.com/content/dam/hikvision/products/S000000001/S000000002/S000000007/S000000026/OFR000042/M000000607/User_Manual/UD10518B_Baseline_User-Manual-of-DS-77-7600NXI-I_P_S-Network-Video-Recorder_V4.1.10_20180611.pdf'),
    reference('Hikvision Download Center', 'https://www.hikvision.com/en/support/download/'),
    reference('Hikvision ISAPI / SDK', 'https://tpp.hikvision.com/IntegrationCenter'),
    reference('Hikvision Embedded Open Platform', 'https://tpp.hikvision.com/HEOP'),
  ]),
  brand('tiandy', 'تیاندی (Tiandy)', ['Tiandy', 'Tiandy Technologies', 'تی اندی'], [
    source('Network Camera User Manual · VCA §5.12', 'https://pliki.genway.pl/Monitoring-IP/Tiandy/Instrukcje/EN_Instrukcja_Tiandy_IPC.pdf#page=114', 'intrusion abandoned removed loitering running illegal-parking heatmap crowd face-detection face-capture people-count workstation-absence image-quality audio-exception'),
    source('VCA Setup · Tripwire and Double Tripwire', 'https://en.tiandy.com/ueditor/php/upload/file/20230905/1693881351963043.pdf', 'native-tripwire multi-line'),
    source('16MP 63X Polar Day Panoramic AEW PTZ Camera', 'https://en.tiandy.com/pro-2023800/63692538.html', 'object-classification auto-tracking'),
  ], [
    reference('Early Warning Setup', 'https://en.tiandy.com/ueditor/php/upload/file/20230905/1693880309529327.pdf'),
    reference('Tiandy Product Downloads', 'https://pl.tiandy.com/download.html'),
  ], 'در بعضی مدل‌ها، فعال‌سازی بعضی تحلیل‌های VCA به‌طور هم‌زمان امکان‌پذیر نیست.'),
  brand('hilook', 'هایلوک (HiLook)', ['HiLook', 'Hi Look', 'های لوک'], [
    source('HiLook NVR User Manual V4.76', 'https://assets.hikvision.com/prd/public/all/doc/m000141869/UD34769B_Baseline_HiLook_Network-Video-Recorder_User-Manual_V4.76.000_20240604.PDF', 'smart-motion native-tripwire intrusion enter-area leave-area human vehicle target-filter tampering smart-search'),
  ], [], 'حفاظت پیرامونی، بسته به مدل، در دوربین یا دستگاه ضبط پردازش می‌شود.'),
  brand('hares', 'حارس (Hares)', ['Hares', 'Haress', 'حارس', 'هارس'], [], [
    reference('Hares Network Cameras', 'https://hares.tech/product-category/video-surveillance-systems/network-product/network-camera/'),
  ], 'برای قابلیت‌های اختصاصی حارس، دیتاشیت مدل دوربین را بررسی کنید.'),
  brand('levelone', 'لول‌وان (LevelOne)', ['LevelOne', 'Level One', 'Level1', 'لول وان'], [], [
    reference('LevelOne FCS-1131 datasheet', 'https://www.level1.com/level1_en/productpdf/download/file/id/11357/name/FCS-1131_Fixed_IP_Network_Camera%252C_2-Megapixel%252C_802.3af_PoE.pdf/'),
  ]),
  brand('dahua', 'داهوا (Dahua)', ['Dahua', 'Dahua Technology', 'Zhejiang Dahua', 'داهوا'], [
    source('WizMind IPC-HFW7459Z1-Z10-PV-X', 'https://previous.dahuasecurity.com/ceen/products/All-Products/Network-Cameras/WizMind-7-Series/Smart-Dual-Light/IPC-HFW7459Z1-Z10-PV-X', 'native-tripwire intrusion speed loitering crowd illegal-parking abandoned removed object-classification animal target-filter metadata ppe face-detection face-recognition human-attributes people-count occupancy parking-occupancy anpr target-search smart-motion'),
    source('Dahua Network Camera Web 3.0', 'https://material.dahuasecurity.com/uploads/cpq/DOR/PUM0003494/Dahua%20Network%20Camera%20Web%203.0_OperationManual_V2.1.4.pdf', 'stereo heatmap auto-tracking audio-exception'),
  ], [
    reference('Dahua Wiki', 'https://dahuawiki.com/'),
    reference('Dahua Download Center', 'https://www.dahuasecurity.com/support/downloadCenter'),
  ]),
  brand('uniview', 'یونی‌ویو (Uniview / UNV)', ['Uniview', 'UNV', 'Zhejiang Uniview', 'یونی ویو'], [
    source('IPC3635SS-ADF28(40)KMC-I1 datasheet', 'https://global.uniview.com/us/res/202410/29/20241029_1917128_%E3%80%90Datasheet%E3%80%91UNV%20IPC3635SS-ADF28%2840%29KMC-I1%205MP%20HD%20Intelligent%20Light%20and%20Audible%20Warning%20Fixed%20Eyeball%20Network%20Camera20241012%EF%BC%88Public%EF%BC%89_988815_612240_0.pdf#page=4', 'native-tripwire intrusion enter-area leave-area object-classification target-filter people-count crowd-density nonmotor'),
    source('UNV EZStation 3.0', 'https://global.uniview.com/us/Products/Software/PC_Management_Software/EZStation/SWP-EZStation-3-0/', 'face-detection face-capture face-comparison smart-search'),
    source('UNV-Link', 'https://global.uniview.com/Products/Software/Software_Mobile_APP/UNV_Link/UNV-Link-Android/', 'smart-motion auto-tracking tampering mask high-temp'),
  ]),
  brand('axis', 'اکسیس (Axis)', ['Axis', 'Axis Communications', 'اکسیس', 'اکسس'], [
    source('AXIS Object Analytics User Manual', 'https://help.axis.com/en-us/axis-object-analytics', 'native-tripwire object-in-area loitering object-count occupancy occupancy-alarm tailgating helmet object-classification target-filter'),
    source('AXIS Video Analytics Applications', 'https://www.axis.com/en-us/products/video-analytics', 'intrusion anpr privacy sound-class ppe people-count'),
    source('AXIS Scene Metadata', 'https://developer.axis.com/analytics/axis-scene-metadata/', 'metadata'),
    source('AXIS Image Health Analytics', 'https://help.axis.com/en-us/axis-image-health-analytics', 'image-quality defocus obstruction'),
    source('AXIS Speed Monitor', 'https://help.axis.com/en-us/axis-speed-monitor', 'speed'),
  ], [reference('AXIS Developer Documentation', 'https://developer.axis.com/')]),
  brand('bosch', 'بوش (Bosch)', ['Bosch', 'Bosch Security Systems', 'بوش'], [
    source('Bosch VCA 8.10 Software Manual', 'https://cdn.commerce.boschsecurity.com/public/documents/VCA_8.10_Operation_Manual_enUS_88154623371.pdf', 'smart-motion native-tripwire object-in-area enter-area leave-area intrusion loitering wrong-direction speed abandoned removed object-count trajectory object-direction object-size object-color object-classification geolocation tampering metadata smart-search flow'),
  ]),
  brand('hanwha', 'هانوا ویژن (Hanwha Vision)', ['Hanwha', 'Hanwha Vision', 'Hanwha Techwin', 'Wisenet', 'هانوا'], [
    source('SightMind · Camera and App Compatibility', 'https://support.hanwhavision.com/hc/en-001/articles/47256903389971-SightMind-Which-cameras-and-AI-applications-are-supported', 'people-count vehicle-count queue heatmap occupancy'),
    source('Retail & Business AI Pack AIA-C01RET', 'https://www.hanwhavision.com/en-ca/products/product-details/AIA-C01RET', 'human object-count customer-traffic queue-length removed demographics'),
    source('Traffic AI Pack AIA-C01TRF', 'https://www.hanwhavision.com/mea/products/product-details/AIA-C01TRF', 'vehicle vehicle-class speed wrong-way congestion nonmotor traffic-flow'),
    source('OnCloud Similarity Search', 'https://support.hanwhavision.com/hc/en-001/articles/53906948216979-OnCloud-How-to-Configure-and-Enable-Similarity-Search', 'appearance-search'),
  ], [reference('Hanwha Vision Software', 'https://www.hanwhavision.com/us/products/software')]),
  brand('vivotek', 'ویوتک (VIVOTEK)', ['Vivotek', 'Vivotek Inc', 'ویوتک'], [
    source('VIVOTEK Smart VCA · Rule and License Matrix', 'https://www.vivotek.com/en-US/solutions/technology/smart-vca', 'smart-motion native-tripwire intrusion loitering running face-detection crowd removed abandoned'),
  ], [], 'بستهٔ Smart VCA در بعضی مدل‌ها به مجوز نیاز دارد.'),
  brand('avigilon', 'اویجیلون (Avigilon)', ['Avigilon', 'اویجیلون'], [
    source('Avigilon Unity · Appearance Search', 'https://docs.avigilon.com/bundle/unity-video-player-8-1/page/using/appearance-search.htm', 'appearance-search'),
    source('Avigilon Unity · Unusual Motion and Activity', 'https://docs.avigilon.com/bundle/unity-video-client-8-3/page/system-management/unusual-motion-activity.htm', 'unusual-behavior anomaly'),
    source('Avigilon Unity · Event Search', 'https://docs.avigilon.com/bundle/unity-video-client-8-9/page/investigation-and-evidence/search-methods/searching-events.htm', 'smart-search'),
  ]),
  brand('ipro', 'آی‌پرو (i-PRO)', ['i-PRO', 'iPRO', 'آی پرو'], [
    source('i-PRO Edge AI Analytics', 'https://i-pro.com/products_and_solutions/en/media/documentation_file/lineupcatalog-amer#page=27', 'smart-motion native-tripwire intrusion loitering wrong-direction tailgating human vehicle nonmotor face-detection scene-change abandoned illegal-parking sound-class gunshot scream glass-break privacy occupancy occupancy-alarm people-count custom-model metadata best-shot'),
    source('i-PRO Active Guard Web API', 'https://i-pro.com/products_and_solutions/en/surveillance/faq-list/en120776', 'face-comparison attribute-search demographics vehicle-count'),
  ], [reference('i-PRO Extension Software Interfaces', 'https://i-pro.com/products_and_solutions/en/surveillance/learning-and-support/device-integration/extension-software')]),
  brand('milesight', 'مایل‌سایت (Milesight)', ['Milesight', 'مایل سایت'], [
    source('Milesight Edge AI · VCA 2.0 and MSense', 'https://www.milesight.com/security/technology/ai-technology', 'smart-motion native-tripwire enter-area leave-area intrusion loitering abandoned removed people-count bidirectional-count occupancy heatmap face-detection face-attributes human-attributes clothing-color hat mask glasses vehicle-class helmet sound-class gunshot glass-break fight fall anpr attribute-search'),
    source('Milesight Camera AI Function Tuning', 'https://support.milesight.com/support/solutions/articles/69000884578--ipc-event-milesight-cameras-ai-function-tuning', 'object-count vehicle-count target-filter'),
  ]),
  brand('mobotix', 'موبوتیکس (MOBOTIX)', ['Mobotix', 'موبوتیکس'], [
    source('MOBOTIX Analytics AI Certified App', 'https://www.mobotix.com/en/mobotix-certified-apps/analytics-ai', 'object-classification human vehicle animal object-count people-count heatmap object-in-area nonmotor'),
    source('MOBOTIX Area Protection and Mask Detection', 'https://www.mobotix.com/en/node/15893', 'intrusion mask'),
  ]),
  brand('huawei', 'هواوی (Huawei)', ['Huawei', 'Huawei Technologies', 'هواوی'], [
    source('Huawei Intelligent Traffic Management', 'https://e.huawei.com/marketingcloud/pep/asset/20000001/Material/12261ee640f844ba8b769c0de599fe95/M3T1A669N1260980481968226545/Huawei%20Intelligent%20Traffic%20Management%20Solution.pdf#page=5', 'anpr speed red-light wrong-way lane-violation traffic-flow'),
  ], [reference('Huawei Intelligent Transportation System', 'https://e.huawei.com/eu/industries/urban-traffic/urban-traffic-management/intelligent-transportation-system')]),
  brand('pelco', 'پلکو (Pelco)', ['Pelco', 'پلکو'], [
    source('Pelco Hardened PTZ Operations Manual', 'https://www.pelco.com/fs/documents/pelco-hardened-ptz-operations-manual-en.pdf#page=54', 'native-tripwire enter-area leave-area object-in-area object-count loitering wrong-direction'),
  ], [reference('Pelco Smart Analytics', 'https://www.pelco.com/products/smart-analytics')]),
  brand('honeywell', 'هانِی‌ول (Honeywell)', ['Honeywell', 'هانی ول'], [
    source('Honeywell 60 Series AI IP Camera', 'https://buildings.honeywell.com/in/en/products/by-category/video-systems/cameras/dome-cameras/60-series-ai-ip-camera', 'smart-motion native-tripwire intrusion loitering people-count face-detection abandoned removed'),
  ]),
  brand('geovision', 'ژئوویژن (GeoVision)', ['GeoVision', 'Geo Vision', 'ژئو ویژن'], [
    source('GeoVision GV-VMS V20 User Manual', 'https://dlcdn.geovision.com.tw/Manual/VMS/EN/V20/GV-VMS_User_Manual_V20.pdf', 'intrusion object-count crowd face-detection'),
    source('GeoVision Cloud Camera User Manual', 'https://dlcdn.geovision.com.tw/Manual/IPCAM/EN/Cloud_Camera/GV-Cloud_Cameras_User%27s_Manual.pdf#page=56', 'native-tripwire human vehicle'),
  ]),
  brand('acti', 'اکتی (ACTi)', ['ACTi', 'ACTi Corporation', 'اکتی'], [
    source('ACTi Camera AI Technology', 'https://www.acti.com/technologies/camera-ai-technology', 'human vehicle object-classification'),
    source('ACTi Camera Firmware Manual', 'https://download.acti.com/?id=33220#page=110', 'native-tripwire intrusion loitering'),
    source('ACTi People Counting', 'https://www.acti.com/technologies/people-counting', 'people-count'),
    source('ACTi Vehicle Counting', 'https://www.acti.com/applications/vehicle-counting-and-traffic-management', 'vehicle-count traffic-flow'),
  ]),
  brand('sunell', 'سانل (Sunell)', ['Sunell', 'سانل'], [
    source('Sunell SN-TPC4207KV-F Thermal Camera', 'https://www.sunellsecurity.com/products/bullet-thermal-camera/sn-tpc4207kv-f.shtml', 'native-tripwire intrusion object-classification fire high-temp'),
    source('Sunell SN-TPC4203KT Thermal User Manual', 'https://www.sunellsecurity.com/resources/file/2025/06/16/SN-TPC4203KT_Thermal_Imaging_Bullet_Network_Camera_User_Manual_Web5.0_V1.4.pdf', 'temp-anomaly'),
  ]),
  brand('provision-isr', 'پروویژن (Provision-ISR)', ['Provision-ISR', 'Provision ISR', 'Provision', 'پروویژن'], [
    source('Provision-ISR DDA Hardware and Analytics Matrix', 'https://provision-isr.com/dda/', 'native-tripwire intrusion loitering illegal-parking object-classification target-filter object-count queue metadata face-detection face-recognition heatmap audio-exception anpr parking-occupancy fire high-temp auto-tracking obstruction'),
  ]),
  brand('tvt', 'تی‌وی‌تی (TVT)', ['TVT', 'TVT Digital', 'TVT Digital Technology', 'تی وی تی'], [
    source('TVT Network Camera · IVD Specifications', 'https://en.tvt.net.cn/products/1945.html', 'native-tripwire intrusion enter-area leave-area object-classification loitering illegal-parking abandoned removed crowd object-count heatmap scene-change defocus image-quality audio-exception face-detection face-capture metadata human-attributes nonmotor'),
  ]),
  brand('idis', 'آیدیس (IDIS)', ['IDIS', 'آیدیس'], [
    source('IDIS Deep Learning DV-1304 Retail Box', 'https://idisglobal.com/index/latest_view/2926', 'people-count queue queue-length heatmap occupancy mask'),
  ]),
  brand('dallmeier', 'دالمایر (Dallmeier)', ['Dallmeier', 'دالمایر'], [
    source('Dallmeier AI Essential Apps', 'https://www.dallmeier.com/products/video-analytics-ai/ai-essential-apps', 'smart-motion tampering native-tripwire loitering intrusion target-filter object-classification people-count occupancy-alarm vehicle-count illegal-parking metadata'),
    source('Dallmeier AI Person Attributes App', 'https://www.dallmeier.com/products/video-analytics-ai/ai-person-attributes-app', 'human-attributes clothing-color'),
  ]),
  brand('tplink-vigi', 'تی‌پی‌لینک ویجی (TP-Link VIGI)', ['TP-Link VIGI', 'TP-Link', 'VIGI', 'تی پی لینک'], [
    source('VIGI C385 v1 Datasheet', 'https://static.tp-link.com/upload/product-overview/2024/202410/20241004/VIGI%20C385%20%201.0%20Datasheet.pdf', 'smart-motion native-tripwire human vehicle target-filter tampering object-classification abandoned removed'),
    source('VIGI Zone and Loitering Configuration', 'https://www.tp-link.com/au/support/faq/4729/', 'intrusion enter-area leave-area loitering'),
  ], [reference('VIGI Cloud VMS User Guide', 'https://www.tp-link.com/us/document/24330/')]),
  brand('reolink', 'ریولینک (Reolink)', ['Reolink', 'ریولینک'], [
    source('Reolink Smart Detection', 'https://support.reolink.com/articles/900002812826-Introduction-to-Reolink-Smart-Detection/', 'human vehicle animal package-delivery'),
    source('Reolink Smart Detection Model Matrix', 'https://support.reolink.com/articles/5114827897497-Which-Camera-Supports-Smart-Detection/', 'native-tripwire intrusion loitering'),
    source('Reolink Auto Tracking', 'https://support.reolink.com/articles/4405344985625-Introduction-to-Auto-Tracking/', 'auto-tracking'),
  ]),
  brand('ubiquiti', 'یوبیکیوتی (Ubiquiti / UniFi Protect)', ['Ubiquiti', 'UniFi', 'UniFi Protect', 'یوبیکیوتی'], [
    source('UniFi Protect AI Detections and Facial Recognition', 'https://help.ui.com/hc/en-us/articles/360058867233-UniFi-Protect-Cameras-AI-Detections-and-Facial-Recognition', 'native-tripwire human vehicle animal package-delivery face-detection face-recognition sound-class'),
    source('UniFi Protect AI LPR Setup', 'https://help.ui.com/hc/en-us/articles/29457139215511-AI-LPR-Setup-in-UniFi-Protect', 'anpr'),
  ], [reference('UniFi Alarm Manager', 'https://help.ui.com/hc/en-us/articles/27721287753239-UniFi-Alarm-Manager-Customize-Alerts-Integrations-and-Automations-Across-UniFi')]),
  brand('infinova', 'اینفینووا (Infinova)', ['Infinova', 'اینفینووا'], [
    source('Infinova VH221-A5 Datasheet', 'https://www.infinova.com/DownloadPdf/VH221-A5-Datasheet-en-202204-R1.pdf', 'native-tripwire intrusion tampering defocus image-quality crowd crowd-density people-count vehicle-count queue-length loitering speed fall abandoned removed'),
  ], [reference('Infinova Video Analytics Configuration', 'https://download.infinova.com/V2217/_Documents/Security%20Management%20System%20-%20Configuring%20Video%20Analytics.pdf')]),
  brand('cp-plus', 'سی‌پی پلاس (CP Plus)', ['CP Plus', 'CPPlus', 'سی پی پلاس'], [
    source('CP Plus CP-UNC-VE41ZL5C-VMDS-Q Datasheet', 'https://cpplusworld.com/cp-unc-ve41zl5c-vmds-q', 'native-tripwire intrusion abandoned removed crowd loitering smart-motion object-classification people-count tampering scene-change audio-exception face-detection face-capture face-attributes face-quality occupancy-alarm queue-length queue-wait-alarm defocus'),
  ], [reference('CP Plus Orange Series NVR User Manual', 'https://cpplusworld.com/orange-series/img/User_Manual_NVR.pdf')]),
]

export const ruleBrands: readonly RuleBrand[] = catalogBrands

function normalizeBrand(value: string) {
  return value.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '')
}

export function findRuleBrand(manufacturer?: string | null): RuleBrand {
  const normalized = normalizeBrand(manufacturer ?? '')
  return ruleBrands.find(({ id, aliases }) => [id, ...aliases].some((alias) => normalizeBrand(alias) === normalized))
    ?? ruleBrands[0]
}

export function getBrandTemplateSource(brandId: string, templateId: string): RuleDocumentation | undefined {
  const match = catalogBrands.find(({ id }) => id === brandId)
    ?.sources.find(({ templates }) => templates.includes(templateId))
  return match && { label: match.label, url: match.url }
}

export function templatesForBrand(brandId: string): readonly RuleTemplate[] {
  if (brandId === 'industry') return ruleTemplates

  const brand = catalogBrands.find(({ id }) => id === brandId)
  const supportedTemplates = new Set(brand?.sources.flatMap(({ templates }) => templates))
  return ruleTemplates.filter(({ id, kind }) => kind !== 'external' || supportedTemplates.has(id))
}
