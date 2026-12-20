"""Builds backend/src/project_nutrition/data/price_reference.json.

Prices are DRAFT approximate Indian retail averages in INR, written from general knowledge.
They are not copied from any store or website and must be reviewed before use.
Line format: name | aliases (comma separated) | unit | price_inr
Run: python3 scripts/build_price_reference.py
"""
import json
import re
from collections import Counter
from pathlib import Path

AS_OF = "2026-12"
SECTIONS = []


def section(category, subcategory, text):
    SECTIONS.append((category, subcategory, text))


section("vegetables", "vegetable", """
Onion|pyaz,ulli,kanda|kg|40
Tomato|tamatar,thakkali|kg|40
Potato|aloo,batata,urulaikizhangu|kg|35
Carrot|gajar|kg|50
Cabbage|patta gobi|kg|35
Cauliflower|gobi,phool gobi|kg|50
Brinjal|baingan,eggplant,vankaya|kg|50
Bottle gourd|lauki,dudhi,sorakaya|kg|40
Ridge gourd|turai,peerkangai|kg|60
Bitter gourd|karela,pavakkai|kg|60
Snake gourd|padwal,pudalangai|kg|50
Ash gourd|petha,winter melon,poosanikai|kg|40
Pumpkin|kaddu,parangikai|kg|35
Okra|bhindi,ladies finger,vendakkai|kg|60
Cucumber|kakdi,kheera|kg|40
Green peas|matar,hara matar|kg|120
French beans|beans,farasbi|kg|80
Cluster beans|gavar,guar|kg|80
Broad beans|sem,avarakkai|kg|80
Green capsicum|shimla mirch,bell pepper|kg|80
Red capsicum|red bell pepper|kg|220
Yellow capsicum|yellow bell pepper|kg|220
Green chilli|hari mirch,pachai milagai|kg|80
Raw banana|kacha kela,vazhakkai|kg|50
Raw mango|kaccha aam,kairi|kg|80
Drumstick|moringa pods,sahjan,murungakkai|kg|100
Beetroot|chukandar|kg|50
Radish|mooli,daikon|kg|40
Turnip|shalgam|kg|40
Sweet potato|shakarkandi|kg|60
Elephant foot yam|suran,yam,senai kizhangu|kg|80
Colocasia|arbi,seppankizhangu|kg|80
Tapioca|cassava,kappa|kg|50
Pointed gourd|parwal|kg|80
Ivy gourd|tindora,kundru,kovakkai|kg|60
Raw papaya|kaccha papita|kg|40
Raw jackfruit|kathal|kg|60
Chayote|chow chow,bangalore brinjal|kg|40
Kohlrabi|knol khol|kg|50
Broccoli||kg|120
Zucchini||kg|100
Baby corn||kg|120
Sweet corn cob|bhutta,corn on the cob|piece|15
Button mushroom|mushroom|kg|300
Ginger|adrak,inji|kg|120
Garlic|lahsun,poondu|kg|200
Lemon|nimbu,lime|piece|5
Fresh coconut|nariyal,thengai|piece|35
Tender coconut|elaneer,coconut water fruit|piece|50
Plantain stem|vazhaithandu|piece|30
Banana flower|vazhaipoo|piece|30
Lotus stem|kamal kakdi|kg|150
Cherry tomato||kg|150
Celery||bunch|30
Leek||kg|150
Amla|gooseberry,indian gooseberry|kg|100
Lettuce|salad leaves|piece|40
Avocado||piece|80
Spring garlic|hara lahsun|bunch|25
""")

section("vegetables", "leafy", """
Spinach|palak|bunch|20
Fenugreek leaves|methi leaves,methi|bunch|20
Coriander leaves|dhania patta,cilantro|bunch|15
Mint leaves|pudina|bunch|15
Curry leaves|kadi patta,kari patta|bunch|10
Dill leaves|suva,shepu|bunch|20
Amaranth leaves|chaulai,thotakura,keerai|bunch|20
Spring onion|green onion|bunch|25
Sorrel leaves|gongura,ambadi|bunch|20
Mustard greens|sarson ka saag|bunch|20
Bathua|chenopodium|bunch|15
Drumstick leaves|moringa leaves,murungai keerai|bunch|15
""")

section("vegetables", "fruit", """
Banana|kela,vazhaipazham|dozen|60
Apple|seb|kg|180
Orange|santra|kg|80
Sweet lime|mosambi|kg|80
Papaya|papita|kg|50
Pomegranate|anar|kg|180
Green grapes|angoor|kg|100
Black grapes||kg|120
Watermelon|tarbooz|kg|25
Muskmelon|kharbuja|kg|50
Guava|amrud|kg|70
Pineapple|ananas|piece|60
Ripe mango|aam|kg|120
Sapota|chikoo|kg|80
Pear|nashpati|kg|150
Kiwi||piece|25
Strawberry||kg|300
Dragon fruit||piece|60
Custard apple|sitaphal|kg|120
Lychee||kg|200
Plum|aloo bukhara|kg|180
Fresh fig|anjeer fresh|kg|400
Cherries||kg|600
Jamun|java plum|kg|200
Ber|jujube|kg|80
""")

section("grains_pulses", "rice", """
Sona masoori rice||kg|60
Basmati rice||kg|120
Ponni rice|raw rice|kg|55
Idli rice||kg|50
Parboiled rice|boiled rice,ushna rice|kg|55
Brown rice||kg|90
Red rice|matta rice|kg|90
Black rice||kg|250
Thick poha|rice flakes,aval|kg|60
Thin poha||kg|65
Puffed rice|murmura,mamra,pori|kg|90
Rice flour|arisi maavu|kg|60
Rice rava|rice semolina|kg|70
Idli rava||kg|60
Broken rice|nukka|kg|40
Sticky rice||kg|120
""")

section("grains_pulses", "wheat and flour", """
Whole wheat|gehun,wheat grain|kg|40
Whole wheat flour|atta,godhumai maavu|kg|48
Maida|refined flour,all purpose flour|kg|45
Semolina|sooji,rava,suji|kg|55
Wheat rava|dalia,broken wheat|kg|60
Gram flour|besan,kadalai maavu|kg|90
Corn flour|makki ka atta,maize flour|kg|55
Cornstarch|corn starch|kg|100
Sattu|roasted gram flour|kg|110
Multigrain atta||kg|70
Rye flour||kg|180
Almond flour||kg|900
Coconut flour||kg|350
""")

section("grains_pulses", "millet and other grains", """
Finger millet|ragi,nachni|kg|70
Ragi flour|finger millet flour|kg|75
Sorghum|jowar,cholam|kg|60
Jowar flour|sorghum flour|kg|65
Pearl millet|bajra,kambu|kg|55
Bajra flour||kg|60
Foxtail millet|kangni,thinai,navane|kg|100
Little millet|kutki,samai|kg|110
Barnyard millet|sanwa,kuthiraivali|kg|120
Kodo millet|varagu|kg|100
Proso millet|chena,panivaragu|kg|110
Oats|rolled oats|kg|110
Quinoa||kg|400
Barley|jau|kg|70
Buckwheat flour|kuttu atta|kg|130
Water chestnut flour|singhara atta|kg|180
Amaranth flour|rajgira atta|kg|150
Vermicelli|semiya,sevai|kg|80
Sabudana|tapioca pearls,sago|kg|90
Pasta|penne,fusilli|kg|150
Macaroni||kg|100
Spaghetti||kg|150
Corn grits|makai dalia|kg|60
Cornflakes||kg|350
Muesli||kg|350
""")

section("grains_pulses", "pulses", """
Toor dal|arhar dal,pigeon pea,tuvaram paruppu|kg|160
Chana dal|bengal gram split,kadalai paruppu|kg|100
Moong dal|yellow moong,split green gram,pasi paruppu|kg|120
Whole moong|green gram,sabut moong,pachai payaru|kg|110
Moong dal with skin|chilka moong|kg|110
Urad dal|white urad dal,ulutham paruppu|kg|130
Whole urad|black urad,sabut urad,kali dal|kg|120
Masoor dal|red lentil,mysore dal|kg|100
Whole masoor|brown lentil|kg|100
Kabuli chana|white chickpea,chole,kondakadalai|kg|120
Kala chana|black chickpea,desi chana|kg|90
Rajma|kidney beans|kg|140
Red rajma|red kidney beans|kg|140
Lobia|black eyed peas,karamani,chawli|kg|110
Dried green peas|sukha matar|kg|90
White peas|vatana,safed vatana|kg|90
Horse gram|kulthi,kollu,ulavalu|kg|100
Moth beans|matki,moth|kg|110
Soya chunks|soya nuggets,meal maker|kg|140
Soybean||kg|100
Val beans|field beans,avarekalu|kg|130
Roasted chana|bhuna chana,pottukadalai|kg|120
Raw peanuts|groundnut,moongfali,verkadalai|kg|130
""")

section("dairy", "milk and curd", """
Full cream milk|whole milk,doodh|litre|66
Toned milk||litre|56
Double toned milk||litre|50
Curd|dahi,yogurt,thayir|kg|80
Toned curd||kg|70
Buttermilk|chaas,mor,majjiga|litre|30
Lassi||litre|80
Greek yogurt||kg|250
Fresh cream|malai|litre|220
Milk powder||kg|400
Condensed milk||kg|250
Khoya|mawa,khova|kg|450
Skimmed milk||litre|55
Flavoured milk||litre|90
""")

section("dairy", "paneer, ghee and cheese", """
Paneer|cottage cheese|kg|380
Ghee|clarified butter,cow ghee|kg|650
Buffalo ghee||kg|700
Butter|white butter,makhan|kg|550
Salted butter||kg|550
Cheese slices|processed cheese slices|kg|500
Processed cheese block|cheddar|kg|450
Mozzarella|pizza cheese|kg|500
Cheese spread||kg|500
Cream cheese||kg|700
Parmesan||kg|1500
Whey protein||kg|2000
""")

section("others", "egg, meat and fish", """
Egg|anda,muttai|piece|7
Chicken with bone|chicken curry cut|kg|220
Boneless chicken||kg|330
Chicken breast||kg|350
Chicken liver||kg|180
Mutton|goat meat|kg|800
Lamb||kg|900
Rohu|rohu fish|kg|250
Catla||kg|250
Pomfret|paplet|kg|700
Seer fish|surmai,vanjaram,king fish|kg|900
Sardine|mathi,tarli|kg|200
Mackerel|bangda,ayala,kanangeluthi|kg|220
Prawns|shrimp,jhinga,eral|kg|600
Crab|nandu|kg|500
Tuna||kg|400
Basa||kg|250
Tilapia||kg|200
Squid|calamari|kg|400
Anchovies|nethili,mandeli|kg|300
Hilsa|ilish|kg|1500
Salmon||kg|1500
Dry fish|karuvadu,sukka bombil|kg|800
Duck egg||piece|12
Quail egg||piece|4
""")

section("spices", "whole spices", """
Cumin seeds|jeera,seeragam|kg|600
Mustard seeds|rai,sarson,kadugu|kg|130
Fenugreek seeds|methi seeds,vendhayam|kg|120
Fennel seeds|saunf,sombu|kg|300
Coriander seeds|dhania,malli|kg|200
Black pepper|kali mirch,milagu|kg|800
White pepper||kg|1100
Green cardamom|elaichi,yelakkai|kg|3000
Black cardamom|badi elaichi|kg|1600
Cloves|laung,kirambu|kg|1000
Cinnamon stick|dalchini,pattai|kg|600
Cassia bark|taj|kg|500
Bay leaf|tej patta,biryani ilai|kg|200
Star anise|chakri phool,annasi poo|kg|800
Mace|javitri|kg|3000
Nutmeg|jaiphal,jathikai|kg|1500
Dried red chilli|sabut lal mirch,vara milagai|kg|300
Byadgi chilli|byadgi mirch|kg|450
Guntur chilli||kg|280
Kashmiri chilli|kashmiri mirch|kg|600
Poppy seeds|khus khus,gasagasalu|kg|1100
White sesame seeds|til,ellu|kg|220
Black sesame seeds|kala til|kg|250
Carom seeds|ajwain,omam|kg|350
Nigella seeds|kalonji,karunjeeragam|kg|400
Asafoetida|hing,perungayam|kg|2500
Black cumin|shahi jeera,kala jeera|kg|1200
Stone flower|kalpasi,dagad phool|kg|800
Dried mango powder|amchur|kg|400
Dried pomegranate seeds|anardana|kg|500
Tamarind|imli,puli|kg|200
Kokum|kokam,punarpuli|kg|600
Dried fenugreek leaves|kasuri methi|kg|500
Dry ginger|sonth,sukku|kg|400
Saffron|kesar|gram|350
Dried amla||kg|400
Long pepper|pippali,thippili|kg|900
Cubeb pepper|kabab chini|kg|1500
Marathi moggu|kapok buds|kg|1500
Dried curry leaves||kg|400
Dried mint||kg|500
""")

section("spices", "ground spices and masalas", """
Turmeric powder|haldi,manjal podi|kg|220
Raw turmeric|kachi haldi|kg|100
Turmeric whole|haldi gaanth|kg|200
Red chilli powder|lal mirch powder,milagai thool|kg|350
Kashmiri chilli powder||kg|600
Coriander powder|dhania powder,malli thool|kg|200
Cumin powder|jeera powder|kg|650
Black pepper powder||kg|900
Garam masala||kg|600
Sambar powder||kg|400
Rasam powder||kg|400
Curry powder||kg|400
Chaat masala||kg|500
Chana masala|chole masala|kg|500
Rajma masala||kg|500
Pav bhaji masala||kg|500
Biryani masala||kg|600
Kitchen king masala||kg|500
Tandoori masala||kg|600
Meat masala||kg|600
Chicken masala||kg|600
Fish masala|fish curry masala|kg|600
Bisi bele bath powder||kg|450
Vangi bath powder||kg|450
Puliyogare powder|tamarind rice powder|kg|450
Idli podi|gunpowder,milagai podi|kg|450
Kerala sambar masala||kg|450
Chettinad masala||kg|550
Goda masala||kg|550
Kolhapuri masala||kg|550
Dabeli masala||kg|500
Tea masala||kg|600
Milk masala||kg|900
Jaljeera powder||kg|450
Sabzi masala||kg|450
Paneer masala||kg|500
Dal tadka masala||kg|500
Garlic powder||kg|400
Onion powder||kg|350
Ginger powder||kg|400
Red chilli flakes||kg|400
Oregano||kg|600
Mixed herbs||kg|800
Italian seasoning||kg|800
Dried basil||kg|800
Paprika||kg|700
Cinnamon powder||kg|700
Cardamom powder||kg|3200
Cloves powder||kg|1100
Nutmeg powder||kg|1600
Black salt|kala namak|kg|60
Rock salt|sendha namak|kg|60
Iodized salt|salt,namak,uppu|kg|22
Table salt||kg|22
Sea salt||kg|60
Himalayan pink salt||kg|120
""")

section("oils", "cooking oil and fat", """
Sunflower oil||litre|130
Groundnut oil|peanut oil,kadalai ennai|litre|190
Mustard oil|sarson ka tel,kadugu ennai|litre|160
Kachi ghani mustard oil||litre|170
Coconut oil|thengai ennai|litre|220
Sesame oil|gingelly oil,til oil,nallennai|litre|380
Rice bran oil||litre|140
Palm oil||litre|110
Soybean oil||litre|120
Corn oil||litre|200
Canola oil||litre|180
Safflower oil||litre|250
Olive oil|extra virgin olive oil|litre|900
Pomace olive oil||litre|700
Vanaspati|dalda,hydrogenated fat|kg|120
Margarine||kg|250
Cold pressed groundnut oil||litre|350
Cold pressed coconut oil||litre|400
Cold pressed sesame oil||litre|600
Refined oil||litre|130
Cooking spray||piece|350
Flaxseed oil||litre|600
Avocado oil||litre|1200
""")

section("others", "sugar and sweeteners", """
Sugar|cheeni,sakkarai|kg|48
Jaggery|gur,bellam,vellam|kg|70
Jaggery powder|gur powder|kg|90
Palm jaggery|karupatti,tadgola|kg|200
Brown sugar||kg|80
Icing sugar|powdered sugar|kg|70
Rock sugar|mishri,kalkandu|kg|120
Honey|shahad,then|kg|400
Maple syrup||litre|1800
Stevia||piece|200
Date syrup||kg|450
Glucose powder||kg|150
""")

section("others", "dry fruits and seeds", """
Almonds|badam|kg|900
Cashew nuts|kaju,mundiri|kg|900
Walnuts|akhrot|kg|1200
Pistachios|pista|kg|1500
Raisins|kishmish,dry grapes|kg|400
Dates|khajoor,pericham pazham|kg|300
Dried figs|anjeer|kg|1200
Dried apricots|khubani|kg|700
Prunes||kg|800
Roasted peanuts||kg|140
Pumpkin seeds||kg|700
Sunflower seeds||kg|400
Flax seeds|alsi,ali vidai|kg|200
Chia seeds||kg|500
Melon seeds|magaz|kg|600
Makhana|fox nuts,lotus seeds|kg|1200
Chironji|charoli|kg|2000
Mixed dry fruits||kg|900
Dried cranberries||kg|800
Tutti frutti||kg|200
Dry coconut|copra,kobbari|kg|300
Desiccated coconut||kg|350
Hazelnuts||kg|1800
Pecans||kg|2500
Brazil nuts||kg|2500
Macadamia||kg|3500
Pine nuts|chilgoza|kg|6000
Black raisins||kg|500
Dried blueberries||kg|1200
Coconut chips||kg|500
Peanut chikki||kg|250
Til chikki||kg|300
""")

section("others", "plant-based and vegetarian proteins", """
Tofu||kg|300
Soy milk||litre|120
Almond milk||litre|250
Oat milk||litre|300
Coconut milk|thengai paal|litre|200
Coconut cream||litre|300
Coconut milk powder||kg|500
Tempeh||kg|600
Seitan||kg|700
Vegan butter||kg|600
Vegan cheese||kg|900
Nutritional yeast||kg|2000
Peanut butter||kg|300
Almond butter||kg|1200
Tahini||kg|700
Hummus||kg|400
""")

section("others", "sauces, pickles and pastes", """
Tomato ketchup||kg|140
Soy sauce||litre|150
Green chilli sauce||kg|120
Red chilli sauce||kg|130
Schezwan sauce||kg|250
Vinegar||litre|70
Rice vinegar||litre|200
Mayonnaise||kg|200
Mustard sauce||kg|250
Mango pickle|aam ka achar,mavadu|kg|250
Lemon pickle|nimbu achar|kg|250
Mixed pickle||kg|250
Garlic pickle||kg|300
Gongura pickle||kg|400
Tomato puree||kg|150
Tomato paste||kg|250
Tamarind paste||kg|250
Ginger garlic paste||kg|200
Green chilli paste||kg|200
Coriander mint chutney||kg|250
Jam|fruit jam|kg|220
Chocolate syrup||kg|250
Pasta sauce||kg|300
Pizza sauce||kg|300
Barbecue sauce||kg|350
Worcestershire sauce||litre|400
Fish sauce||litre|350
Hot sauce||litre|400
Thokku|pickle paste|kg|350
Pickled onion||kg|250
Pickled jalapeno||kg|400
Olives||kg|600
Capers||kg|1500
Gherkins||kg|350
Sun dried tomatoes||kg|900
Kimchi||kg|600
""")

section("others", "bakery, snacks and packaged", """
Papad|urad papad,appalam|kg|300
Rice papad|sandige,vadam|kg|400
Sago papad||kg|350
Biscuits|marie biscuit|kg|100
Rusk||kg|150
White bread||piece|45
Brown bread||piece|55
Pav|ladi pav,dinner rolls|piece|40
Burger bun||piece|10
Pizza base||piece|40
Whole wheat tortilla||piece|12
Instant noodles||piece|14
Egg noodles||kg|150
Rice noodles||kg|180
Glass noodles||kg|250
Khakhra||kg|350
Namkeen mixture||kg|250
Chips||kg|400
Popcorn kernels||kg|120
Poha mix||kg|150
Upma mix||kg|150
Idli mix||kg|150
Dosa mix||kg|150
Idli batter||kg|70
Dosa batter||kg|70
Ready chapati||piece|8
Ready paratha||piece|15
Frozen peas||kg|200
Frozen sweet corn||kg|200
Frozen mixed vegetables||kg|200
Frozen french fries||kg|250
Canned chickpeas||piece|90
Canned sweet corn||piece|80
Canned baked beans||piece|150
Canned tomatoes||piece|120
Canned kidney beans||piece|100
Canned mushrooms||piece|120
Canned pineapple||piece|130
Boondi||kg|250
Sev|besan sev|kg|250
Murukku||kg|350
Thattai||kg|350
Mysore pak||kg|600
Rava laddu||kg|450
Gulab jamun mix||kg|250
Kheer mix||kg|250
""")

section("others", "beverages and baking", """
Tea leaves|chai patti,CTC tea|kg|450
Assam tea||kg|500
Green tea||kg|1500
Filter coffee powder||kg|700
Instant coffee||kg|2000
Cocoa powder||kg|600
Malted drink powder|horlicks,bournvita|kg|350
Packaged fruit juice||litre|120
Drinking water||litre|20
Coconut water packaged||litre|80
Soda||litre|40
Baking powder||kg|200
Baking soda|sodium bicarbonate|kg|80
Dry yeast||kg|600
Custard powder||kg|250
Gelatin||kg|1200
Agar agar||kg|3000
Vanilla essence||piece|40
Rose water||litre|200
Kewra water||litre|200
Food colour||piece|30
Chocolate chips||kg|500
Dark chocolate||kg|700
Pectin||kg|1500
Sprinkles||kg|600
""")

section("others", "regional ingredients", """
Urad flour||kg|130
Moong flour||kg|130
Chickpea flour coarse|ladoo besan|kg|95
Idiyappam flour|string hopper flour|kg|70
Puttu flour||kg|70
Appam flour||kg|70
Banana chips||kg|350
Jackfruit chips||kg|450
Tapioca chips||kg|300
Coconut jaggery||kg|200
Fish tamarind|kudampuli,malabar tamarind|kg|600
Moringa powder||kg|600
Curry leaf powder||kg|500
Neem flowers||kg|300
Dried sundakkai|turkey berry|kg|500
Dried manathakkali|black nightshade|kg|600
Sun dried chilli|mor milagai|kg|500
Curd chilli||kg|500
Panch phoron|five spice|kg|500
Bengali mustard paste||kg|300
Poppy seed paste||kg|1200
Dried lotus seeds||kg|1200
Sarson ka saag mix||kg|100
Makki atta||kg|55
Kadhi pakora mix||kg|200
Bhatura mix||kg|150
Dhokla mix||kg|180
Thepla mix||kg|150
Misal masala||kg|500
Kasundi||kg|400
""")

# Everyday names an agent may use for an item. Added to each item's aliases so the validator recognises them.
# Vague words such as "vegetables" or "spices" are NOT added on purpose: agents must name the ingredient.
EXTRA_ALIASES = {
    "Sona masoori rice": "rice,cooked rice,steamed rice",
    "Green chilli": "green chili,green chilies,green chillies,chili,chilli,chilies,chillies,chilly",
    "Cumin seeds": "cumin,cumin seed",
    "Kabuli chana": "chickpeas,chickpea,garbanzo beans,chole",
    "Filter coffee powder": "coffee,coffee powder",
    "Tea leaves": "tea,tea powder",
    "Refined oil": "oil,cooking oil,vegetable oil",
    "Drinking water": "water",
    "Lemon": "lemon juice,lime juice",
    "Turmeric powder": "turmeric",
    "Red chilli powder": "chili powder,chilli powder,red chili powder",
    "Dried red chilli": "red chilli,red chili,dry red chilli,dry red chili,whole red chilli",
    "Coriander leaves": "coriander,fresh coriander",
    "Coriander seeds": "coriander",
    "Fresh coconut": "coconut,grated coconut",
    "Mustard seeds": "mustard",
    "Black pepper": "pepper",
    "Urad dal": "urad,split urad dal",
    "Toor dal": "toor,tur dal,arhar,pigeon peas",
    "Moong dal": "moong",
    "Chana dal": "chana",
    "Tamarind": "tamarind pulp",
    "Green cardamom": "cardamom,elaichi",
    "Cinnamon stick": "cinnamon",
    "Asafoetida": "asafetida",
    "Fennel seeds": "fennel",
    "Fenugreek seeds": "fenugreek",
    "Thick poha": "poha,flattened rice,beaten rice",
    "Mint leaves": "mint",
    "Green capsicum": "capsicum",
    "Full cream milk": "milk",
    "Ripe mango": "mango",
    "Whole wheat flour": "wheat flour",
    "Raw peanuts": "peanuts,peanut",
    "Cashew nuts": "cashew,cashews",
    "Chicken with bone": "chicken",
    "White bread": "bread",
    "Roasted chana": "roasted gram",
    "Sambar powder": "sambhar powder",
    "White sesame seeds": "sesame,sesame seeds,gingelly seeds",
    "Fresh cream": "cream,cooking cream",
    "Green peas": "peas,fresh peas",
    "Sweet corn cob": "corn,sweet corn,corn kernels",
    "Corn flour": "makki flour,cornmeal",
}

# Conversion constants for items that are priced in one unit but used in another (Task 11, shopping list builder).
#   piece_kg: kg in one piece (one coconut, one green chilli)    bunch_kg: kg in one bunch
#   piece_ml: ml of juice in one piece (a lemon)
# Rough everyday averages written from general knowledge. Not measured. Review before real use.
CONVERSIONS = {
    "Fresh coconut": {"piece_kg": 0.4}, "Green chilli": {"piece_kg": 0.005}, "Dried red chilli": {"piece_kg": 0.003},
    "Lemon": {"piece_kg": 0.06, "piece_ml": 30}, "Banana": {"piece_kg": 0.12}, "Sweet corn cob": {"piece_kg": 0.25},
    "Bay leaf": {"piece_kg": 0.0005}, "Papad": {"piece_kg": 0.01}, "White bread": {"piece_kg": 0.4},
    "Brown bread": {"piece_kg": 0.4}, "Pav": {"piece_kg": 0.04},
    "Apple": {"piece_kg": 0.18}, "Orange": {"piece_kg": 0.15}, "Sweet lime": {"piece_kg": 0.2},
    "Ripe mango": {"piece_kg": 0.3}, "Pineapple": {"piece_kg": 1.2}, "Pear": {"piece_kg": 0.2},
    "Guava": {"piece_kg": 0.15}, "Pomegranate": {"piece_kg": 0.3}, "Sapota": {"piece_kg": 0.08}, "Kiwi": {"piece_kg": 0.08},
    "Onion": {"piece_kg": 0.12}, "Tomato": {"piece_kg": 0.1}, "Potato": {"piece_kg": 0.15}, "Carrot": {"piece_kg": 0.08},
    "Brinjal": {"piece_kg": 0.15}, "Cucumber": {"piece_kg": 0.25}, "Green capsicum": {"piece_kg": 0.15},
    "Beetroot": {"piece_kg": 0.15}, "Radish": {"piece_kg": 0.2}, "Ginger": {"piece_kg": 0.015}, "Garlic": {"piece_kg": 0.005},
    "Raw banana": {"piece_kg": 0.2}, "Raw mango": {"piece_kg": 0.25}, "Okra": {"piece_kg": 0.01},
    "Drumstick": {"piece_kg": 0.05}, "Sweet potato": {"piece_kg": 0.2},
    "Spinach": {"bunch_kg": 0.25}, "Fenugreek leaves": {"bunch_kg": 0.15}, "Coriander leaves": {"bunch_kg": 0.1},
    "Mint leaves": {"bunch_kg": 0.1}, "Curry leaves": {"bunch_kg": 0.03}, "Spring onion": {"bunch_kg": 0.2},
    "Amaranth leaves": {"bunch_kg": 0.25}, "Dill leaves": {"bunch_kg": 0.15}, "Sorrel leaves": {"bunch_kg": 0.2},
    "Mustard greens": {"bunch_kg": 0.25}, "Drumstick leaves": {"bunch_kg": 0.1},
}

# ------------------------------------------------------------------ build
items, seen = [], set()
for category, sub, text in SECTIONS:
    for line in text.strip().splitlines():
        name, aliases, unit, price = [p.strip() for p in line.split("|")]
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        extra = [a.strip() for a in EXTRA_ALIASES.get(name, "").split(",") if a.strip()]
        aliases = ",".join([aliases] + extra) if extra else aliases
        slug = re.sub(r"[^a-z0-9]+", "_", key).strip("_")
        items.append({
            "id": slug or f"item_{len(items)}",
            "name": name,
            "aliases": [a.strip() for a in aliases.split(",") if a.strip()],
            "category": category,
            "subcategory": sub,
            "unit": unit,
            "price_inr": float(price),
            **CONVERSIONS.get(name, {}),
        })

unknown_names = sorted(set(CONVERSIONS) - {i["name"] for i in items})
assert not unknown_names, f"CONVERSIONS names not in the price list: {unknown_names}"

out = {
    "meta": {
        "currency": "INR",
        "as_of": AS_OF,
        "status": "DRAFT estimate. Not verified against any store. Review before use.",
        "source": "Approximate Indian retail averages written from general knowledge. Not copied from any website.",
        "units": ["kg", "litre", "piece", "bunch", "dozen", "gram"],
        "categories": ["vegetables", "grains_pulses", "dairy", "spices", "oils", "others"],
        "note": "All costs shown to users must be labelled as estimates (FR-ING-06).",
        "conversions": "Optional per item: piece_kg, bunch_kg, piece_ml. Used to change a quantity into the price unit.",
        "item_count": len(items),
    },
    "items": items,
}
path = Path(__file__).resolve().parents[1] / "backend/src/project_nutrition/data/price_reference.json"
path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(len(items), "items written to", path)
print(dict(Counter(i["category"] for i in items)))
