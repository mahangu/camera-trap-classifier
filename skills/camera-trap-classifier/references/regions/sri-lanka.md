# Regional Disambiguation Guide: Sri Lanka Camera Traps

Field-guide morphological cues (RGB and monochrome IR) for Sri Lankan
camera-trap wildlife, with emphasis on wet-zone, lowland forest, and urban
wetland camera traps. Pair with `sri-lanka.synonyms.json` when normalizing
legacy folder names.

## Non-Wildlife Buckets
- **`Ghost`**: Empty / false trigger (wind, foliage, dappled light, rain).
- **`Homo-sapiens`**: Person, partial limbs/clothing, boots, carried gear.
- **`Vehicle`**: Car, tuk-tuk, motorbike, golf cart, riding mower, tractor.

## High-Confusion Mammal Pairs

### Felids (Fishing Cat vs Rusty-Spotted Cat vs Domestic Cat)
- **`Prionailurus-viverrinus` (Fishing cat)**: Stocky muscular medium wild
  felid; **short thick tail (~1/3 body length)**; longitudinal rows of elongated
  dark flank spots/streaks; parallel dark stripes over forehead/crown/neck;
  **small rounded ears with bright pale/white back-spots (ocelli)** visible even
  in IR; broad heavy muzzle; shorter sturdy legs.
- **`Prionailurus-rubiginosus` (Rusty-spotted cat)**: Very small wild felid
  (~1–1.6 kg, smaller than a house cat); small rounded ears; 4 dark forehead
  stripes + 2 cheek stripes; relatively long (~50% body length) **unmarked or
  faintly banded** slender tail (longer/slimmer than fishing cat, lacks heavy
  rings).
- **`Felis-catus` (Domestic cat)**: Slenderer build; **taller pointed triangular
  ears without bright ocelli**; long slender tail (~2/3–1× body); domestic coats
  (solid black/white/ginger, tuxedo, calico, vertical mackerel tabby), sometimes
  wearing a collar.

### Civets & Mongooses (Check Tail, Ears & Gait First!)
- **Civets vs Mongooses in IR:** Civets show bright eye-shine, taller gait,
  clearly visible ears rising above the crown, and bold high-contrast markings;
  mongooses hold a low flat tubular profile with tiny ears flush against the
  skull.
- **`Viverricula-indica` (Small Indian civet)**: Slender viverrid, pointed
  snout, **bold black-and-white ringed tail** (crisp even in IR), longitudinal
  rows of dark body spots/stripes, large close-set ears on top of head.
- **`Paradoxurus-hermaphroditus` (Asian palm civet)**: Stockier civet with
  **long uniformly dark/black unringed tail**, bright **pale facial mask patches
  around eyes/forehead/muzzle** (glow clearly in IR), dark legs/feet.
- **`Paradoxurus-zeylonensis` (Golden palm civet — endemic)**: Similar civet
  build and unringed tail, uniform warm golden/cinnamon coat **lacking bold
  white facial mask patches** (drop to `medium` in IR if facial mask is
  ambiguous).
- **`Urva-smithii` (Ruddy mongoose)**: Elongated mongoose with diagnostic
  **jet-black tail tip (~5–8 cm) curved upward** while walking (visible in both
  RGB and IR).
- **`Urva-fusca` (Indian brown mongoose)**: Uniform dark chocolate/blackish-
  brown coat, **dark feet/legs**, thick dark tapering tail broadest at base.
- **`Urva-edwardsii` (Indian grey mongoose)**: Coarse **salt-and-pepper grizzled
  silvery-grey coat**, paler legs and often pale tail tip.
  *IR warning:* Dark brown fur often reflects near-IR strongly and appears pale
  grey under flash! In monochrome IR, rely on coarse salt-and-pepper grizzling +
  uniformly pale legs (`Urva-edwardsii`) vs smoother pelage + darker feet/tail
  (`Urva-fusca`); drop to `medium` confidence when flash washes out coat tone.

### Rodents & Lagomorphs
- **`Hystrix-indica` (Indian crested porcupine)**: Stout nocturnal rodent with
  long alternating black-and-white banded quills/spines, tall nape crest, white
  rattle-quill tail cluster.
- **`Bandicota-indica` (Greater bandicoot rat)**: Very large, heavy, bulky
  shaggy dark rat; **long bristly guard hairs often form a spiky/shaggy backlit
  halo in IR**, heavy rounded rump, stout blunt muzzle, proportionally small
  ears, thick dark bare tail ≤ body length.
- **`Rodentia` (Smaller rat/mouse, e.g. `Rattus-rattus` / `Mus`)**: Visibly
  smaller sleeker outline, proportionally large thin ears, fine pointed snout,
  whip-thin tail > body length. *(In night IR without scale cues, use `medium`
  confidence if borderline with `Bandicota-indica`.)*
- **`Funambulus-palmarum` (Indian palm squirrel)**: Small diurnal squirrel with
  **three prominent pale longitudinal dorsal stripes** and bushy tail.

### Canids, Primates, Otters & Bats
- **`Canis-familiaris` (Domestic dog)**: Broad muzzle/skull variety, erect or
  drooping ears, often curled/upturned tail, variable domestic coat/collar.
- **`Canis-aureus` (Golden jackal)**: Fox-like narrow pointed muzzle, tall erect
  ears, bushy dark-tipped tail carried straight/low (never curled over back).
- **`Semnopithecus-vetulus` (Purple-faced langur)**: Long limbs, very long
  slender tail (often hanging vertically or arched high), dark face framed by
  bright white cheek whiskers, dark greyish-brown body with pale rump patch.
- **`Macaca-sinica` (Toque macaque)**: Reddish/golden-brown monkey with crown
  hair whorl cap and bare tan/pink face.
- **`Lutra-lutra` (Eurasian otter)**: Sleek aquatic mustelid near water, broad
  flattened head, tiny ears, arched back, long thick smoothly tapering tail.
- **`Chiroptera` (Bat)**: Winged nocturnal mammal, often motion-blurred mid-
  flight near lens.
- **Other Sri Lankan forest/dry-zone mammals (open-vocab):** `Panthera-pardus`,
  `Axis-axis`, `Rusa-unicolor`, `Sus-scrofa`, `Moschiola-meminna`,
  `Melursus-ursinus`, `Elephas-maximus`, `Ratufa-macroura`, `Lepus-nigricollis`.

## High-Confusion Bird Groups

### White Egrets & Storks (Check Bill Ratio, Gape & Feet!)
- **`Ardea-alba` (Great egret)**: Very large tall white egret; long kinked
  S-neck; long sharp pale/yellow dagger bill (~1.5× head length) with **gape
  extending behind the eye**; long black legs and **black feet**.
- **`Ardea-intermedia` (Intermediate egret)**: Medium-large white egret;
  shorter thicker pale/yellow bill (~1× head) with **gape ending under the eye**;
  black legs and black feet.
- **`Egretta-garzetta` (Little egret)**: Smaller graceful white egret;
  **slender black bill (stays dark even in IR)**; black legs with **bright
  yellow feet/toes (pale in IR)**.
- **`Bubulcus-coromandus` (Eastern cattle egret)**: Stocky compact white egret;
  shorter thick neck and heavy jowl; **short stout yellow-orange bill**; buff-
  orange breeding plumes; often foraging on dry grass.
- **`Anastomus-oscitans` (Asian openbill)**: Large stork with unmistakable
  **gap between mandibles** in heavy pale bill, pale body with **black flight
  feathers and black tail**.
- **`Mycteria-leucocephala` (Painted stork)**: Tall stork with long heavy
  decurved yellow bill, black-and-white barred wings, pink tertials, black chest
  band.

### Dark Herons, Bitterns & Wetland Rails
- **`Ardeola-grayii` (Indian pond heron)**: Compact cryptically brown-streaked
  heron when perched; flashes pure white wings in flight.
- **`Butorides-striata` (Striated heron)**: Small hunched heron with **glossy
  dark cap**, slate/greenish-grey pale-edged wing coverts, short yellow-orange
  legs.
- **`Ixobrychus-flavicollis` (Black bittern)**: Medium slaty-black bittern with
  **bright yellow stripe down neck sides**, streaked breast, long dagger bill.
- **`Nycticorax-nycticorax` (Black-crowned night heron)**: Stocky nocturnal
  wetland heron with huge eye, stout dark bill, dark cap/back over pale
  underparts (juvenile heavily brown-streaked/spotted).
- **`Ardea-purpurea` (Purple heron)**: Tall slender dark heron with very long
  snaky rufous-and-black striped neck.
- **`Amaurornis-phoenicurus` (White-breasted waterhen)**: Slaty-dark back/wings,
  **bright white face/throat/breast (stays bright high-contrast in IR)**,
  chestnut undertail, greenish-yellow bill with red base.
- **`Porphyrio-poliocephalus` (Grey-headed swamphen)**: Heavy purplish-blue rail
  with **massive conical red bill + broad frontal shield** and bright white
  undertail triangle (distinct silhouette even in IR).
- **`Gallicrex-cinerea` (Watercock)**: Large long-legged rail (male blackish
  with red frontal horn; female warm scalloped buff-brown).

### Ground & Forest Birds
- **`Vanellus-indicus` (Red-wattled lapwing)**: Black head/throat/breast,
  bright white side-neck patch, red facial wattle, long yellow legs.
- **`Pitta-brachyura` (Indian pitta)**: Plump stubby-tailed jewel bird — emerald
  green back, turquoise wing patch/rump, buff breast, crimson vent, bold black
  eye-stripe.
- **`Centropus-sinensis` (Greater coucal)**: Large crow-sized black ground
  cuckoo with **bright chestnut-rufous wings** and very long broad black tail.
- **`Corvus-splendens` (House crow)**: Glossy black crow with **paler grey nape
  and breast**, slimmer bill.
- **`Corvus-macrorhynchos` (Large-billed crow)**: All-black glossy crow with
  heavy arched bill. *(Use `Corvus-sp` in IR if species cannot be separated.)*
- **`Argya-affinis` (Yellow-billed babbler)**: Scruffy greyish-brown ground bird
  with pale crown, yellowish bill and legs, long tail.
- **`Pycnonotus-luteolus` (White-browed bulbul)**: Olive-brown songbird with
  prominent white eyebrow, dark eye-line, yellowish vent.
- **`Copsychus-saularis` (Oriental magpie-robin)**: Crisp black-and-white (or
  grey-and-white) robin with bold white wing bar and cocked tail.
- **`Dendronanthus-indicus` (Forest wagtail)**: Slender olive-brown ground bird
  with bold double black-and-white wingbars and T-shaped dark breast collar.
- **`Streptopelia-chinensis` (Spotted dove)**: Pinkish-brown dove with black-
  and-white checkered neck patch.
- **`Pavo-cristatus` (Indian peafowl)**: Crown crest, iridescent neck, ornate
  train (male) or green-necked brown peahen.

## Reptiles & Amphibians
- **`Varanus-salvator` (Asian water monitor)**: Large dark lizard with
  **transverse rows of pale/yellowish ocelli/spots across back**, long laterally
  compressed **banded tail**, **nostril close to snout tip**.
- **`Varanus-bengalensis` (Bengal monitor)**: More uniform greyish/olive-brown
  monitor lacking bold ocelli rows, **nostril closer to eye than snout tip**.
  *(Drop to `medium` if head/snout is hidden and dorsal pattern is shadowed.)*
- **`Lissemys-ceylonensis` (Sri Lankan flapshell turtle)**: Smooth round
  leathery olive carapace (no hard polygonal scutes), fleshy tubular snout.
- **`Melanochelys-trijuga` (Indian black pond turtle)**: Hard dark ridged
  carapace with visible scutes.
- **`Anura` (Frog / toad)**: Small amphibian crouched on ground/mud/water edge.
