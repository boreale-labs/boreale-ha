# Changelog

## [0.11.0](https://github.com/boreale-labs/boreale-ha/compare/v0.10.0...v0.11.0) (2027-01-02)


### 🚀 Features

* **alerts:** tell the parents' phones when play time runs out ([#171](https://github.com/boreale-labs/boreale-ha/issues/171)) ([8065442](https://github.com/boreale-labs/boreale-ha/commit/80654423b1cf899579cb08980bd7751905997cba))
* **blueprints:** a bridge's source that stopped answering, and a read when a machine is back ([#67](https://github.com/boreale-labs/boreale-ha/issues/67)) ([d9f5fd6](https://github.com/boreale-labs/boreale-ha/commit/d9f5fd64613d6173ef0537aaf2c58958d0e46201))
* **blueprints:** add play-ends and console-offline blueprints, and a dashboard example ([#96](https://github.com/boreale-labs/boreale-ha/issues/96)) ([0c78dc1](https://github.com/boreale-labs/boreale-ha/commit/0c78dc1cbf7c42832e94c2e3cb91757ad2f87357))
* **blueprints:** spoken announcement and days-off limit ([#121](https://github.com/boreale-labs/boreale-ha/issues/121)) ([96d57d8](https://github.com/boreale-labs/boreale-ha/commit/96d57d86a90a9fd12bf653526679d8d20b417b65))
* **boreale:** expire one-shot orders on the broker after a day ([#141](https://github.com/boreale-labs/boreale-ha/issues/141)) ([2840430](https://github.com/boreale-labs/boreale-ha/commit/2840430e606fc6a6a8da10f1c15a0148c83a6047))
* **branding:** redraw the icon as a console in a house, after Boréale's marks ([#53](https://github.com/boreale-labs/boreale-ha/issues/53)) ([3783243](https://github.com/boreale-labs/boreale-ha/commit/37832434179491cb383a6b6d0cb078d6985d53a9))
* **bridge:** a problems sensor and an event for each journal line ([#71](https://github.com/boreale-labs/boreale-ha/issues/71)) ([c4ec985](https://github.com/boreale-labs/boreale-ha/commit/c4ec98588d17fd8367e2995d06190cec650d1b7b))
* **bridge:** add a Lantern bridge as a device, its state pushed over MQTT ([#64](https://github.com/boreale-labs/boreale-ha/issues/64)) ([e2be578](https://github.com/boreale-labs/boreale-ha/commit/e2be5782137862e67078af7a1121cc5c589d439d))
* **bridge:** add an update entity to the bridge, from its own release check ([#65](https://github.com/boreale-labs/boreale-ha/issues/65)) ([deb1ed9](https://github.com/boreale-labs/boreale-ha/commit/deb1ed95e0d1b1e62c35b8b691dde0fc001d0072))
* **bridge:** count the consoles that wait in the bridge's waiting line ([#203](https://github.com/boreale-labs/boreale-ha/issues/203)) ([e4ad0a3](https://github.com/boreale-labs/boreale-ha/commit/e4ad0a3a9544ec36e8ff45497a159935dd144664))
* **bridge:** repairs for a source that does not answer, the disk, a bridge gone, a newer protocol ([#66](https://github.com/boreale-labs/boreale-ha/issues/66)) ([82e87cf](https://github.com/boreale-labs/boreale-ha/commit/82e87cf4ac90e2ad65abeb57db72c46c4186f7db))
* **bridge:** see, start and end a Lantern bridge's maintenance ([#177](https://github.com/boreale-labs/boreale-ha/issues/177)) ([5eb4423](https://github.com/boreale-labs/boreale-ha/commit/5eb44235dcac64bdb11999ca4fe45ae5e15fd69c))
* **bridge:** show degraded sources, the last backup and the index health ([#145](https://github.com/boreale-labs/boreale-ha/issues/145)) ([a03fd1b](https://github.com/boreale-labs/boreale-ha/commit/a03fd1b5ce316ac3d7bc6449994ef794a04906b9))
* **bridge:** tell when a message is written to a Lantern bridge ([#151](https://github.com/boreale-labs/boreale-ha/issues/151)) ([80ffe94](https://github.com/boreale-labs/boreale-ha/commit/80ffe94d6be19b6e1fbe4d9ac5421d361f0da258))
* **calendar:** add a limits and bedtime calendar ([#98](https://github.com/boreale-labs/boreale-ha/issues/98)) ([c27b42a](https://github.com/boreale-labs/boreale-ha/commit/c27b42a4649ce2ec4df0f6a11eef1237dac95d3e))
* **config-flow:** attach a reinstalled console by its former id ([#143](https://github.com/boreale-labs/boreale-ha/issues/143)) ([2f16c89](https://github.com/boreale-labs/boreale-ha/commit/2f16c89e53b60387531791bb877eadc51f8b3e96))
* **config-flow:** empty what a console left under its former id ([#175](https://github.com/boreale-labs/boreale-ha/issues/175)) ([d96cc99](https://github.com/boreale-labs/boreale-ha/commit/d96cc99d0fed9ebdf72514c8ff695dfcdc918a07))
* **config-flow:** guide the first minutes, from the console to the dashboard ([#168](https://github.com/boreale-labs/boreale-ha/issues/168)) ([5230af0](https://github.com/boreale-labs/boreale-ha/commit/5230af08aed8c98d83a715f5fd49c680c064306e))
* **config-flow:** merge a console that came back under a new id ([#133](https://github.com/boreale-labs/boreale-ha/issues/133)) ([cce2a77](https://github.com/boreale-labs/boreale-ha/commit/cce2a7772c1c3775c9664cf2be122445865670cb))
* **coordinator:** serve a console that runs without PlayGuard's module ([#74](https://github.com/boreale-labs/boreale-ha/issues/74)) ([ff1809d](https://github.com/boreale-labs/boreale-ha/commit/ff1809d8940961be554bce0d36789ef8f20aacdc))
* **dashboard:** a Boréale dashboard, drawn from the consoles' day ([#166](https://github.com/boreale-labs/boreale-ha/issues/166)) ([a4e8b3d](https://github.com/boreale-labs/boreale-ha/commit/a4e8b3d18c2390ea3d96f208989128f9603c8ef5))
* **dashboard:** add a Pulka view and name Switch 2 consoles ([#204](https://github.com/boreale-labs/boreale-ha/issues/204)) ([d830050](https://github.com/boreale-labs/boreale-ha/commit/d8300509e5e9ee490c847c2501364e57c2b82608))
* **dashboard:** add the week and the rules ([#167](https://github.com/boreale-labs/boreale-ha/issues/167)) ([1166a1f](https://github.com/boreale-labs/boreale-ha/commit/1166a1fd18475fcccb3c9adfd19fd4edc02606cd))
* **dashboard:** show the household of linked consoles ([#208](https://github.com/boreale-labs/boreale-ha/issues/208)) ([e10dcce](https://github.com/boreale-labs/boreale-ha/commit/e10dcce3e0401bc8dda360f63399b3c852cfc65d))
* **dashboard:** show what Pulka brought home and keep the holidays ([#170](https://github.com/boreale-labs/boreale-ha/issues/170)) ([7ef3235](https://github.com/boreale-labs/boreale-ha/commit/7ef3235eac7a2abd25782241f8236671dcbcd6aa))
* **dev:** one-command development environment ([#120](https://github.com/boreale-labs/boreale-ha/issues/120)) ([fc165a7](https://github.com/boreale-labs/boreale-ha/commit/fc165a7467484e13a386fc28162b3e0db28047c0))
* **diagnostics:** add PlayShelf's state and log by level ([#101](https://github.com/boreale-labs/boreale-ha/issues/101)) ([b802d20](https://github.com/boreale-labs/boreale-ha/commit/b802d2097d7b68bb8341c7f042905e0a9b835acc))
* **entities:** a clear console page, readable account ids and unbroken sessions ([#165](https://github.com/boreale-labs/boreale-ha/issues/165)) ([1836393](https://github.com/boreale-labs/boreale-ha/commit/1836393a3527b7a54e72cddabf377e011c59cefb))
* **entities:** add eye-care break interval, break length and next break ([#83](https://github.com/boreale-labs/boreale-ha/issues/83)) ([a14f3bb](https://github.com/boreale-labs/boreale-ha/commit/a14f3bba126e0c594b8fae914aa1dbcd899f28f1))
* **entities:** add the weekly limit, played this week and left this week ([#84](https://github.com/boreale-labs/boreale-ha/issues/84)) ([5555093](https://github.com/boreale-labs/boreale-ha/commit/55550930aff82ccfeabdcab299c3a1af7e1563e7))
* **event:** add a time-added event ([#97](https://github.com/boreale-labs/boreale-ha/issues/97)) ([301fa08](https://github.com/boreale-labs/boreale-ha/commit/301fa0897ee602cacf8ee005e5c49b80c6d23ca3))
* **group:** confirm orders for linked consoles on the console ([#212](https://github.com/boreale-labs/boreale-ha/issues/212)) ([998f4c3](https://github.com/boreale-labs/boreale-ha/commit/998f4c36603b6dd643f4228d1f5480bbc8ee8b1d))
* **group:** control linked consoles from Home Assistant ([#209](https://github.com/boreale-labs/boreale-ha/issues/209)) ([c3fbe54](https://github.com/boreale-labs/boreale-ha/commit/c3fbe54c4597b93dc937f89090bcad4420736ae1))
* **group:** show each person's play time across linked consoles ([#211](https://github.com/boreale-labs/boreale-ha/issues/211)) ([3c45e84](https://github.com/boreale-labs/boreale-ha/commit/3c45e84e6c5466025e09288c9bce59d660dd6381))
* **group:** show the common play time of linked consoles ([#207](https://github.com/boreale-labs/boreale-ha/issues/207)) ([fcf5b81](https://github.com/boreale-labs/boreale-ha/commit/fcf5b814e59fe1ee941794b8414f3e80296fbbd7))
* **manifest:** declare MQTT connectivity and trim the Marketplace README ([#135](https://github.com/boreale-labs/boreale-ha/issues/135)) ([6971f80](https://github.com/boreale-labs/boreale-ha/commit/6971f800f8aded18d439c0bfeee356d8ced8be91))
* **media-player:** add a read-only Console media player ([#102](https://github.com/boreale-labs/boreale-ha/issues/102)) ([04721a4](https://github.com/boreale-labs/boreale-ha/commit/04721a4f55e8c0d2cba14f6b4f5b53d598a0435e))
* **orders:** drop repeated orders and cap their pace per setting ([#115](https://github.com/boreale-labs/boreale-ha/issues/115)) ([584ab27](https://github.com/boreale-labs/boreale-ha/commit/584ab275a4664d8c965033cc5181efafd78a7375))
* **orders:** follow each order until the console answers ([#228](https://github.com/boreale-labs/boreale-ha/issues/228)) ([1ebcbfe](https://github.com/boreale-labs/boreale-ha/commit/1ebcbfe82c9d66cfdc3c69a9d4511c79b9ef27d5))
* **orders:** stamp one-shot orders and show the expired reason ([#110](https://github.com/boreale-labs/boreale-ha/issues/110)) ([af12b06](https://github.com/boreale-labs/boreale-ha/commit/af12b0693a279686d3588de5a904ce9ed932d125))
* **playshelf:** events for finished and failed downloads and the empty queue ([#103](https://github.com/boreale-labs/boreale-ha/issues/103)) ([848a080](https://github.com/boreale-labs/boreale-ha/commit/848a080d26ca5ab4cacfb5fc3ec7ee13ad4dd71f))
* **playshelf:** the entities of PlayShelf's module, once the console announces it ([#73](https://github.com/boreale-labs/boreale-ha/issues/73)) ([304283b](https://github.com/boreale-labs/boreale-ha/commit/304283bbdd2d3411ac0426c6fbd20c5d25fdaedd))
* **pulka:** read the app under its new name, Pulka ([#150](https://github.com/boreale-labs/boreale-ha/issues/150)) ([209e02e](https://github.com/boreale-labs/boreale-ha/commit/209e02ec8a81a2bafa9df9a9acd2d53497a879b8))
* **pulka:** resume the downloads and say why one failed ([#172](https://github.com/boreale-labs/boreale-ha/issues/172)) ([71f6611](https://github.com/boreale-labs/boreale-ha/commit/71f661167f537ee79342ffdef91718896d114b29))
* **pulka:** show the current and paused downloads, and tell them to Assist ([#217](https://github.com/boreale-labs/boreale-ha/issues/217)) ([1165dcf](https://github.com/boreale-labs/boreale-ha/commit/1165dcff129fc64e6f4068d6dcbff3c35b3669ed))
* **pulka:** tell Pulka's events in the logbook and as triggers ([#216](https://github.com/boreale-labs/boreale-ha/issues/216)) ([d73b555](https://github.com/boreale-labs/boreale-ha/commit/d73b555447dddc6cac1aff6f68468cec5144f715))
* **repairs:** link each repair to its documentation section ([#119](https://github.com/boreale-labs/boreale-ha/issues/119)) ([ea2c8c7](https://github.com/boreale-labs/boreale-ha/commit/ea2c8c721a14264529f3ce6fe51239ab9cfafa01))
* **sensor:** add a Current app sensor and its icon for every app type ([#78](https://github.com/boreale-labs/boreale-ha/issues/78)) ([7f53f51](https://github.com/boreale-labs/boreale-ha/commit/7f53f514bc690991eaea2706ca1ad502892b8a56))
* **sensor:** disable the sensors of a function the console has off ([#90](https://github.com/boreale-labs/boreale-ha/issues/90)) ([a359c01](https://github.com/boreale-labs/boreale-ha/commit/a359c013276e449f7135dbc004f92ead9f55ffc5))
* **sensor:** say why Play ends and Next break have no value ([#94](https://github.com/boreale-labs/boreale-ha/issues/94)) ([ba82656](https://github.com/boreale-labs/boreale-ha/commit/ba82656909fdaa3f1fae0c5ab8bc1726e09672b3))
* **sensor:** show a failed clock check and its code instead of unknown ([#95](https://github.com/boreale-labs/boreale-ha/issues/95)) ([1252d2a](https://github.com/boreale-labs/boreale-ha/commit/1252d2a8a5b9950d6486b7d785bc5e469845587d))
* **sensor:** show why a sensor is empty instead of unknown ([#89](https://github.com/boreale-labs/boreale-ha/issues/89)) ([7a1ee42](https://github.com/boreale-labs/boreale-ha/commit/7a1ee422817a36a9721f3a0da00c46cf86d8ab50))
* **sensors:** show when PlayGuard last opened and closed, and repair a long closure ([#108](https://github.com/boreale-labs/boreale-ha/issues/108)) ([4bde657](https://github.com/boreale-labs/boreale-ha/commit/4bde657bd48eb173007c5bd690418e7c2799d9d2))
* **sensor:** the agent's memory and uptime as diagnostics ([#75](https://github.com/boreale-labs/boreale-ha/issues/75)) ([e59ddce](https://github.com/boreale-labs/boreale-ha/commit/e59ddce5a3443b3c55addc8465b9543a7fc1a616))
* **services:** align update_daily_restrictions with Home Assistant's Nintendo action ([#87](https://github.com/boreale-labs/boreale-ha/issues/87)) ([87cadfc](https://github.com/boreale-labs/boreale-ha/commit/87cadfc77550e9a812e6a19751dae460507a3081))
* **services:** target consoles by device, entity, area, floor or label ([#116](https://github.com/boreale-labs/boreale-ha/issues/116)) ([6f62d39](https://github.com/boreale-labs/boreale-ha/commit/6f62d3923be7b81721c0476a159b8abc819aa41c))
* **site:** bring the house to life ([#160](https://github.com/boreale-labs/boreale-ha/issues/160)) ([b1ac680](https://github.com/boreale-labs/boreale-ha/commit/b1ac680c95216ee35764c22982917aa0b61f90d0))
* **site:** bump boreale-site for the menu's status badges ([#109](https://github.com/boreale-labs/boreale-ha/issues/109)) ([ff73b42](https://github.com/boreale-labs/boreale-ha/commit/ff73b42cb782820895bef894e18c894f61a5d406))
* **site:** count more of what a visit does ([#181](https://github.com/boreale-labs/boreale-ha/issues/181)) ([e135717](https://github.com/boreale-labs/boreale-ha/commit/e135717b0cf964a8671ae9a6706d9608a2ca9886))
* **site:** dress the opening for the feasts ([#162](https://github.com/boreale-labs/boreale-ha/issues/162)) ([c265719](https://github.com/boreale-labs/boreale-ha/commit/c2657196c3afc3c3e96c01be814a1d1978df2a84))
* **site:** fold the footer on a phone ([#159](https://github.com/boreale-labs/boreale-ha/issues/159)) ([175f316](https://github.com/boreale-labs/boreale-ha/commit/175f3164934138047fecf3c7605c9e874e2d0a4e))
* **site:** redraw the site as a landscape, with a house cut open and real dashboards ([#154](https://github.com/boreale-labs/boreale-ha/issues/154)) ([7ac4861](https://github.com/boreale-labs/boreale-ha/commit/7ac48618567d31045b9a22b6d16b9f4c073927fd))
* **site:** say what the integration changes at home ([#161](https://github.com/boreale-labs/boreale-ha/issues/161)) ([0fc5101](https://github.com/boreale-labs/boreale-ha/commit/0fc5101c2376a2f419e6908b9fdac5eacf188fb1))
* **site:** show the site's own place in shared links ([#157](https://github.com/boreale-labs/boreale-ha/issues/157)) ([5e3fd9b](https://github.com/boreale-labs/boreale-ha/commit/5e3fd9bbd5f41d1591de0ec1a1643b59899755eb))
* **site:** the feasts of the whole year ([#163](https://github.com/boreale-labs/boreale-ha/issues/163)) ([3f4546e](https://github.com/boreale-labs/boreale-ha/commit/3f4546e814a883cd1f2a9054fbbe1d39d4e92c45))
* **site:** try the dashboard's cards on the home page ([#169](https://github.com/boreale-labs/boreale-ha/issues/169)) ([96bb5aa](https://github.com/boreale-labs/boreale-ha/commit/96bb5aa648e017d8e7f36a98fddc20e387f03d35))
* **switch2:** show kaiHEN's release and fork, and add the model option ([#205](https://github.com/boreale-labs/boreale-ha/issues/205)) ([a67ae39](https://github.com/boreale-labs/boreale-ha/commit/a67ae394d2612b78de0196b0fa391c345f54374d))
* **time-request:** answer a child's request for more time ([#219](https://github.com/boreale-labs/boreale-ha/issues/219)) ([3e21fe9](https://github.com/boreale-labs/boreale-ha/commit/3e21fe9cc45c11625dbfa53891856103cbae1a14))
* **update:** add system update entities and clock drift sensors ([#79](https://github.com/boreale-labs/boreale-ha/issues/79)) ([2bc2ecc](https://github.com/boreale-labs/boreale-ha/commit/2bc2ecc65952ea116652ea9e2f40b0fc28a58a50))
* **update:** show Pulka's version and its updates ([#215](https://github.com/boreale-labs/boreale-ha/issues/215)) ([a0ad807](https://github.com/boreale-labs/boreale-ha/commit/a0ad807d665bffa24aedc8d34ca9725f3685a3bf))


### 🐞 Bug Fixes

* **alerts:** do not take a sleeping console's last state for tonight's game ([#186](https://github.com/boreale-labs/boreale-ha/issues/186)) ([8e0213a](https://github.com/boreale-labs/boreale-ha/commit/8e0213acc1b466516ab3e7a93e26a31c651a6cac))
* **assist:** leave a Lantern bridge out of the consoles Assist asks about ([#185](https://github.com/boreale-labs/boreale-ha/issues/185)) ([11e000a](https://github.com/boreale-labs/boreale-ha/commit/11e000a217e2e8ae8c071fd9e2dfdcc2247721a6))
* **branding:** favicon drawn from the kit's small mark ([#60](https://github.com/boreale-labs/boreale-ha/issues/60)) ([78b52a4](https://github.com/boreale-labs/boreale-ha/commit/78b52a4acfbddae564c7bfe946ac95c4f45aefc6))
* **bridge:** cap the size and depth of what the bridge readers accept ([#118](https://github.com/boreale-labs/boreale-ha/issues/118)) ([2dbc08b](https://github.com/boreale-labs/boreale-ha/commit/2dbc08bce8df38ef173b2e0a99d85d55a7f9e153))
* **bridge:** do not go back to the prefix the bridge has left ([#189](https://github.com/boreale-labs/boreale-ha/issues/189)) ([74b1ff3](https://github.com/boreale-labs/boreale-ha/commit/74b1ff3778497fc72c7a567d5f83737eefa237c7))
* **bridge:** log why a Lantern bridge state is not read ([#104](https://github.com/boreale-labs/boreale-ha/issues/104)) ([01a42f4](https://github.com/boreale-labs/boreale-ha/commit/01a42f429b5574b8183126c12e8d0f375dd5231e))
* **bridge:** show the bridge's version and name on its device page ([#190](https://github.com/boreale-labs/boreale-ha/issues/190)) ([68c0032](https://github.com/boreale-labs/boreale-ha/commit/68c0032b02a3a61794c9ee4573c3de39845ef56e))
* **calendar:** add no session when the console wakes up ([#201](https://github.com/boreale-labs/boreale-ha/issues/201)) ([b410213](https://github.com/boreale-labs/boreale-ha/commit/b4102138001afefbf3efdb75553da6aaf1f3e263))
* **calendar:** show no limit nor bedtime while the play timer is off ([#197](https://github.com/boreale-labs/boreale-ha/issues/197)) ([65a7807](https://github.com/boreale-labs/boreale-ha/commit/65a7807e7c7f6563dfd4300fc165ea885ac1204b))
* **ci:** keep habluetooth below 10 and set up the entry before reconfiguring ([#144](https://github.com/boreale-labs/boreale-ha/issues/144)) ([aca3f8e](https://github.com/boreale-labs/boreale-ha/commit/aca3f8e1ed20175f1e3c04dec5fe2c4598e2d7cc))
* **conditions:** describe limit_reached as playing blocked, and use fictional games in the tests ([#62](https://github.com/boreale-labs/boreale-ha/issues/62)) ([4f40973](https://github.com/boreale-labs/boreale-ha/commit/4f409739e20ef07e9f13f6ea8c3416e63af1e42e))
* **config-flow:** stop proposing a console already set up ([#174](https://github.com/boreale-labs/boreale-ha/issues/174)) ([3c60b09](https://github.com/boreale-labs/boreale-ha/commit/3c60b098cb543c1d62a945b6f9279128dfe46acf))
* **coordinator:** cap the size and depth of broker documents ([#113](https://github.com/boreale-labs/boreale-ha/issues/113)) ([2e1e84f](https://github.com/boreale-labs/boreale-ha/commit/2e1e84fc381993750ba41a26660e0e65cfeeb159))
* **coordinator:** do not wait out the delay for an answer of a newer schema ([#76](https://github.com/boreale-labs/boreale-ha/issues/76)) ([e51c089](https://github.com/boreale-labs/boreale-ha/commit/e51c0894f019133a6d9e2c812a141c89794aca97))
* **dashboard:** show the rules when bedtime comes without its hours ([#198](https://github.com/boreale-labs/boreale-ha/issues/198)) ([c014919](https://github.com/boreale-labs/boreale-ha/commit/c0149199dcca355a5b4257a892a5e00d9bb800f8))
* **diagnostics:** redact repair placeholders that name the console ([#136](https://github.com/boreale-labs/boreale-ha/issues/136)) ([cd81b8e](https://github.com/boreale-labs/boreale-ha/commit/cd81b8e2e80c00455a97bf5b132c2dee3a92381a))
* **entities:** keep PlayGuard's entities when it closes and republish the version when the agent returns ([#100](https://github.com/boreale-labs/boreale-ha/issues/100)) ([25afef5](https://github.com/boreale-labs/boreale-ha/commit/25afef54d3b0b7c0f0f56b1171a068cae180a911))
* **i18n:** address the reader formally in German and Portuguese ([#148](https://github.com/boreale-labs/boreale-ha/issues/148)) ([32fded8](https://github.com/boreale-labs/boreale-ha/commit/32fded83e8525730695617ad8f1989515614369f))
* **install:** require Home Assistant 2026.11 and link the Marketplace directly ([#61](https://github.com/boreale-labs/boreale-ha/issues/61)) ([543005b](https://github.com/boreale-labs/boreale-ha/commit/543005bea690a85dc440824341d758d3611b69a1))
* **mqtt:** do not call a console online while the broker is away ([#195](https://github.com/boreale-labs/boreale-ha/issues/195)) ([67e7f96](https://github.com/boreale-labs/boreale-ha/commit/67e7f96a76e7cb0aaed745b6c7bb7e7deaf6af73))
* **mqtt:** keep a console with its own prefix on the topics it publishes ([#188](https://github.com/boreale-labs/boreale-ha/issues/188)) ([aa52899](https://github.com/boreale-labs/boreale-ha/commit/aa528992ca36a565cbbac633641f67c76e653f67))
* **mqtt:** read a value of the wrong kind as unknown everywhere ([#192](https://github.com/boreale-labs/boreale-ha/issues/192)) ([0e47eb5](https://github.com/boreale-labs/boreale-ha/commit/0e47eb539f05109cd21f900dfe0afb97f72561b7))
* **orders:** take away the refusal told under a former id ([#199](https://github.com/boreale-labs/boreale-ha/issues/199)) ([bc5b3c4](https://github.com/boreale-labs/boreale-ha/commit/bc5b3c4f077bb2d2eec8049cbdd0c2809fa42c4b))
* **pulka:** hide Pulka's entities while it does not report ([#179](https://github.com/boreale-labs/boreale-ha/issues/179)) ([097b047](https://github.com/boreale-labs/boreale-ha/commit/097b0471a8bb9bfbae411f929d318ffc1db07d38))
* **release:** name pre-releases after their tag ([#85](https://github.com/boreale-labs/boreale-ha/issues/85)) ([9ef61b6](https://github.com/boreale-labs/boreale-ha/commit/9ef61b653f119ac6345028b9c7a433c1211698e8))
* **repairs:** close the repairs of an id the console no longer has ([#191](https://github.com/boreale-labs/boreale-ha/issues/191)) ([fe06099](https://github.com/boreale-labs/boreale-ha/commit/fe06099d65b4ebdb9ebac8b934d4e4f4e85f3407))
* **repairs:** close the taken-over repair once the old integration is gone ([#92](https://github.com/boreale-labs/boreale-ha/issues/92)) ([3586730](https://github.com/boreale-labs/boreale-ha/commit/3586730be28e15ad90b405f34b383675b1f2e61f))
* **repairs:** compare only PlayGuard's own agents, and ignore a former id ([#146](https://github.com/boreale-labs/boreale-ha/issues/146)) ([df23c38](https://github.com/boreale-labs/boreale-ha/commit/df23c381460891e79e59d135a6c07291e3a7a29b))
* **repairs:** compare the agent with the releases of its own source ([#147](https://github.com/boreale-labs/boreale-ha/issues/147)) ([a597888](https://github.com/boreale-labs/boreale-ha/commit/a597888486c9c7429385ee1bc03e8916635aad80))
* **repairs:** drop the PlayGuard-closed alert ([#129](https://github.com/boreale-labs/boreale-ha/issues/129)) ([fbeb9e6](https://github.com/boreale-labs/boreale-ha/commit/fbeb9e68b3276478523d75059b72c175ad085c3f))
* **repairs:** link repairs to their config entry ([#137](https://github.com/boreale-labs/boreale-ha/issues/137)) ([194f72d](https://github.com/boreale-labs/boreale-ha/commit/194f72d19f0bfa9257d88eec4240ebc834a6ce58))
* **sensor:** fall back on the play log for used screen time without the timer ([#88](https://github.com/boreale-labs/boreale-ha/issues/88)) ([4241ffe](https://github.com/boreale-labs/boreale-ha/commit/4241ffe2b5a89e45f05b670317784ca704a28c58))
* **sensor:** keep an account's statistics right when a homebrew changes hands ([#152](https://github.com/boreale-labs/boreale-ha/issues/152)) ([fad02d7](https://github.com/boreale-labs/boreale-ha/commit/fad02d75da50accdf6fbf3bc481efb37843d3cdb))
* **sensors:** add up the time of two games of the same name ([#196](https://github.com/boreale-labs/boreale-ha/issues/196)) ([432472c](https://github.com/boreale-labs/boreale-ha/commit/432472c07dad5c67a65159ea6ce44f8389b363a8))
* **site:** blur the page under the header when it scrolls ([#155](https://github.com/boreale-labs/boreale-ha/issues/155)) ([06d72f2](https://github.com/boreale-labs/boreale-ha/commit/06d72f2a8f0fb0c31374717aa2d6d529ddffb5f4))
* **site:** bump boreale-site to v1.2.0 ([#86](https://github.com/boreale-labs/boreale-ha/issues/86)) ([f7f3c9e](https://github.com/boreale-labs/boreale-ha/commit/f7f3c9e11be41b312d0e55a2bf9bd80da6a932e3))
* **site:** count a page without what its visitor typed ([#180](https://github.com/boreale-labs/boreale-ha/issues/180)) ([443c12f](https://github.com/boreale-labs/boreale-ha/commit/443c12f741669bb45e9d80e39dc42937406d88a4))
* **site:** keep a visit to one site ([#182](https://github.com/boreale-labs/boreale-ha/issues/182)) ([24286cb](https://github.com/boreale-labs/boreale-ha/commit/24286cb25b88db9d0ac7a8fb944d1157d876d541))
* **site:** link removal (DMCA) requests from the footer ([#214](https://github.com/boreale-labs/boreale-ha/issues/214)) ([cd59c60](https://github.com/boreale-labs/boreale-ha/commit/cd59c609669125fbf96fd3f3ba693153acbef4d5))
* **site:** stop showing Atlas's data tag as a version ([#158](https://github.com/boreale-labs/boreale-ha/issues/158)) ([7023f60](https://github.com/boreale-labs/boreale-ha/commit/7023f602cf4b11ca8cf1ab917c799151d5c1795d))
* **site:** texts follow the size asked in the browser, the skip link goes to the title ([#176](https://github.com/boreale-labs/boreale-ha/issues/176)) ([f3faffc](https://github.com/boreale-labs/boreale-ha/commit/f3faffc7df117c73faa6b4e623f14b948e4c89a1))
* **statistics:** keep the accounts' history when the week does not give it ([#187](https://github.com/boreale-labs/boreale-ha/issues/187)) ([f556c49](https://github.com/boreale-labs/boreale-ha/commit/f556c49d4d20f034085d0df0b5178ee3db26273a))
* **statistics:** put a day on its own date where midnight is not on the hour ([#194](https://github.com/boreale-labs/boreale-ha/issues/194)) ([c7e3f16](https://github.com/boreale-labs/boreale-ha/commit/c7e3f1606fd3e7e029211be295cc5e2917e81f80))
* **tests:** follow the manifest version instead of hard-coding it ([#142](https://github.com/boreale-labs/boreale-ha/issues/142)) ([d848909](https://github.com/boreale-labs/boreale-ha/commit/d848909d28519b0232963dde3711e795bfb139c9))
* **update:** accept the app's full build as its version ([#91](https://github.com/boreale-labs/boreale-ha/issues/91)) ([9746f00](https://github.com/boreale-labs/boreale-ha/commit/9746f003e93579a2bdbbe9ab3de53c882e7dff7d))
* **update:** read has_update instead of faking up to date ([#138](https://github.com/boreale-labs/boreale-ha/issues/138)) ([1998698](https://github.com/boreale-labs/boreale-ha/commit/1998698fccd2edad778101b67135b2565a3ced47))
* **update:** read PlayGuard's release again soon after a failure ([#200](https://github.com/boreale-labs/boreale-ha/issues/200)) ([4b50519](https://github.com/boreale-labs/boreale-ha/commit/4b5051955f5cd8d915dc2b5a199868f077a45932))


### ✨ Polish

* **coordinator:** skip entity writes when a state only moved in time ([#122](https://github.com/boreale-labs/boreale-ha/issues/122)) ([071f384](https://github.com/boreale-labs/boreale-ha/commit/071f38455f47d3620fda202a697d36f59f8895cf))
* **init:** raise from the entry functions instead of returning a boolean ([#140](https://github.com/boreale-labs/boreale-ha/issues/140)) ([c17d3a8](https://github.com/boreale-labs/boreale-ha/commit/c17d3a84a0028bf490ac967f8ec4a97e5f16f8cf))
* **setup:** log the set-up's duration and tell the version in the background ([#134](https://github.com/boreale-labs/boreale-ha/issues/134)) ([4528610](https://github.com/boreale-labs/boreale-ha/commit/4528610b4e3efc87e002c2af4f00eaebe4b033b3))
* **setup:** subscribe to the console topics all at once ([#93](https://github.com/boreale-labs/boreale-ha/issues/93)) ([d8e718d](https://github.com/boreale-labs/boreale-ha/commit/d8e718dd85f0ac3b5884bb38c07d526989f89e69))
* **site:** the header and page chrome come from boreale-site ([#55](https://github.com/boreale-labs/boreale-ha/issues/55)) ([9f1f75b](https://github.com/boreale-labs/boreale-ha/commit/9f1f75b1639357988c191d1791609a0e85df0d11))


### 🧰 Other

* **branding:** take the Horizon icon from the brand kit ([#202](https://github.com/boreale-labs/boreale-ha/issues/202)) ([4175619](https://github.com/boreale-labs/boreale-ha/commit/4175619bcc97d04bde22c5f6325dbba620ba043e))
* **branding:** take the icon, banner, social preview and site icons from Boréale's kit ([#58](https://github.com/boreale-labs/boreale-ha/issues/58)) ([bab3822](https://github.com/boreale-labs/boreale-ha/commit/bab3822130a5263262439d5a36366ea1ecfe3cc2))
* **ci:** update ruff to 0.17.8 ([#227](https://github.com/boreale-labs/boreale-ha/issues/227)) ([0b06e3e](https://github.com/boreale-labs/boreale-ha/commit/0b06e3e90d220301ee24fcefd263fa3dfc5581cf))
* **repo:** point repository references at boreale-labs ([#125](https://github.com/boreale-labs/boreale-ha/issues/125)) ([3e3d6d3](https://github.com/boreale-labs/boreale-ha/commit/3e3d6d3b43169572cc91c37263935c54523d7392))
* **site:** bump boreale-site and use an em dash in the title ([#124](https://github.com/boreale-labs/boreale-ha/issues/124)) ([d70aa65](https://github.com/boreale-labs/boreale-ha/commit/d70aa6566dc40de9117e8031afdd9cf456ea456e))
* **site:** bump boreale-site pin to 2e36bfd ([#127](https://github.com/boreale-labs/boreale-ha/issues/127)) ([fb6b219](https://github.com/boreale-labs/boreale-ha/commit/fb6b219684076727718444cf2cb2333ea6a7c193))
* **site:** date the pages of the sitemap ([#230](https://github.com/boreale-labs/boreale-ha/issues/230)) ([1a25911](https://github.com/boreale-labs/boreale-ha/commit/1a25911ef8d556028e8ad29b71668aace57f203e))
* **site:** list Bivouac and Pulka's new address in the menu ([#178](https://github.com/boreale-labs/boreale-ha/issues/178)) ([31ae085](https://github.com/boreale-labs/boreale-ha/commit/31ae0856860c834d64f5396d66e4a9a02deb0a12))
* **site:** move boreale-site to the new ha mark ([#54](https://github.com/boreale-labs/boreale-ha/issues/54)) ([f572873](https://github.com/boreale-labs/boreale-ha/commit/f5728737f81abb264d96443bdeeb4e9d7c46da17))
* **site:** say Pulka in the site's menu and footer ([#153](https://github.com/boreale-labs/boreale-ha/issues/153)) ([43f6059](https://github.com/boreale-labs/boreale-ha/commit/43f6059f5444723f17f7d9be2829f142f9684c54))
* **site:** tell IndexNow what changed, and shorten descriptions ([#231](https://github.com/boreale-labs/boreale-ha/issues/231)) ([b45a959](https://github.com/boreale-labs/boreale-ha/commit/b45a95916dc89cc14027f43282517c8d86d5d01d))


### 🧪 Tests

* **agent:** run a made-up agent by hand and the real agent in CI ([#106](https://github.com/boreale-labs/boreale-ha/issues/106)) ([f5111c8](https://github.com/boreale-labs/boreale-ha/commit/f5111c86366b0c5a6a37b6848dd0aa8c56ced0ff))
* **alerts:** open the options of an entry already migrated ([#193](https://github.com/boreale-labs/boreale-ha/issues/193)) ([53de5f9](https://github.com/boreale-labs/boreale-ha/commit/53de5f9ada9cb2ea49528a7819196e0d5e5e360f))
* **bridge:** stop two tests failing on a busy runner, and hold habluetooth below 10 ([#222](https://github.com/boreale-labs/boreale-ha/issues/222)) ([9771b19](https://github.com/boreale-labs/boreale-ha/commit/9771b1940f8ae38cae1998e7a368c481b8796ead))
* **broker:** scenarios on a real Mosquitto with a simulated agent ([#99](https://github.com/boreale-labs/boreale-ha/issues/99)) ([f044fc1](https://github.com/boreale-labs/boreale-ha/commit/f044fc143b5fdcc45337bd1cb1907a5af4bf9cbc))
* **dashboard:** wait for the answer to an order to leave the line ([#173](https://github.com/boreale-labs/boreale-ha/issues/173)) ([22b96c9](https://github.com/boreale-labs/boreale-ha/commit/22b96c9141744c66ee488eebdaa1f62da8767a58))
* **entities:** snapshot the entities and the diagnostics ([#114](https://github.com/boreale-labs/boreale-ha/issues/114)) ([254dc84](https://github.com/boreale-labs/boreale-ha/commit/254dc84de600b2a24bc1993b7e8f6b7c73ad1c86))
* **statistics:** keep the test off a period already compiled ([#156](https://github.com/boreale-labs/boreale-ha/issues/156)) ([2953d00](https://github.com/boreale-labs/boreale-ha/commit/2953d00a497daad9d0a826fdf0538b47c5c77382))


### 📚 Documentation

* **branding:** rename the README and brand images to Boréale for Home Assistant ([#50](https://github.com/boreale-labs/boreale-ha/issues/50)) ([c3962ee](https://github.com/boreale-labs/boreale-ha/commit/c3962ee19f077cd8d24a5979b4666ca5a2bc8699))
* **broker:** add a ready-to-copy Mosquitto ACL ([#112](https://github.com/boreale-labs/boreale-ha/issues/112)) ([f71e721](https://github.com/boreale-labs/boreale-ha/commit/f71e7211c7e3847339d5d6682b99b0fec6eea051))
* **broker:** give each console an account limited to its own topics ([#218](https://github.com/boreale-labs/boreale-ha/issues/218)) ([d95321a](https://github.com/boreale-labs/boreale-ha/commit/d95321a4eaacc84d7328be95e924025f0a809e62))
* **entities:** the state comes at least every 5 minutes; a silence is not offline ([#130](https://github.com/boreale-labs/boreale-ha/issues/130)) ([316b684](https://github.com/boreale-labs/boreale-ha/commit/316b684afd0530f67e4e3e642b25c3be01fd1462))
* **github:** adopt the new pull request template ([#77](https://github.com/boreale-labs/boreale-ha/issues/77)) ([af4b8f5](https://github.com/boreale-labs/boreale-ha/commit/af4b8f584c6a968418ab785df9a6cf1eb30bccfb))
* **readme:** a dashboard for a Lantern bridge, tested against the bridge's entities ([#68](https://github.com/boreale-labs/boreale-ha/issues/68)) ([1c02375](https://github.com/boreale-labs/boreale-ha/commit/1c0237533d4cc24512d79f953c754df659f82fc1))
* **readme:** align the README on the common grid ([#123](https://github.com/boreale-labs/boreale-ha/issues/123)) ([7b08617](https://github.com/boreale-labs/boreale-ha/commit/7b08617f7d77503447e978867bc7e618e13b891e))
* **readme:** install from the Marketplace, which replaces HACS in Home Assistant 2026.11 ([#59](https://github.com/boreale-labs/boreale-ha/issues/59)) ([c4f9dd3](https://github.com/boreale-labs/boreale-ha/commit/c4f9dd3b30448de488f942ca32d93c6ec7171c7e))
* **readme:** refresh the Household card pictures ([#210](https://github.com/boreale-labs/boreale-ha/issues/210)) ([0fd41ec](https://github.com/boreale-labs/boreale-ha/commit/0fd41ecdb5f0307ae4d9578ec183e0ecd768be01))
* **readme:** what the integration adds, with real captures ([#164](https://github.com/boreale-labs/boreale-ha/issues/164)) ([213f212](https://github.com/boreale-labs/boreale-ha/commit/213f2129701d2a83848b61835364820ae22a0dd9))
* **site:** document the broker ACL, bounded documents, order limits and targets ([#117](https://github.com/boreale-labs/boreale-ha/issues/117)) ([6b1fd21](https://github.com/boreale-labs/boreale-ha/commit/6b1fd21b3ec90e5de81a3d404c82bebacf959208))
* **site:** name Boréale for Home Assistant in the home page's lede and use fictional captures in the README ([#52](https://github.com/boreale-labs/boreale-ha/issues/52)) ([b5ff4a6](https://github.com/boreale-labs/boreale-ha/commit/b5ff4a66488cdb2a9b6919cf0812f615b252ac6d))
* **site:** say how the integration is made, in the READMEs and the site's footer ([#57](https://github.com/boreale-labs/boreale-ha/issues/57)) ([644bdcd](https://github.com/boreale-labs/boreale-ha/commit/644bdcd32008a0dd8d69a8bd19b683420f5b4188))

## [0.10.0](https://github.com/JigSawFr/boreale-ha/compare/v0.9.0...v0.10.0) (2026-10-31)


### 🚀 Features

* **sensor:** the Boréale homebrews' notifications, from their shared bell ([#45](https://github.com/JigSawFr/boreale-ha/issues/45)) ([77330be](https://github.com/JigSawFr/boreale-ha/commit/77330be16f4d5c0be174a88befc6ba20977afb55))
* **site:** build on boreale-site, with Boréale's header and a dashboard hero ([#47](https://github.com/JigSawFr/boreale-ha/issues/47)) ([4ba613d](https://github.com/JigSawFr/boreale-ha/commit/4ba613d4d28d166af9fe93b698ce325e2974887c))

## [0.9.0](https://github.com/JigSawFr/boreale-ha/compare/v0.8.0...v0.9.0) (2026-10-30)


### ⚠ BREAKING CHANGES

* **init:** the domain is boreale; automations using the triggers and conditions playguard.* must use boreale.*.

### 🚀 Features

* **activity:** what the console is doing, and the homebrews counted ([387c4c0](https://github.com/JigSawFr/boreale-ha/commit/387c4c02740aa20e74670fc22be4f549e008a775))
* **assist:** the play time as an action's response, and intents for Assist and AI assistants ([387c4c0](https://github.com/JigSawFr/boreale-ha/commit/387c4c02740aa20e74670fc22be4f549e008a775))
* **automation:** the console's own triggers and conditions in the automation editor ([387c4c0](https://github.com/JigSawFr/boreale-ha/commit/387c4c02740aa20e74670fc22be4f549e008a775))
* **coordinator:** follow the console to Boréale's topic tree ([#40](https://github.com/JigSawFr/boreale-ha/issues/40)) ([3392446](https://github.com/JigSawFr/boreale-ha/commit/3392446ceb93fc00eb22236968dd456f5ebb563c))
* **i18n:** German, Spanish, Italian, Japanese, Korean, Dutch, Portuguese, Russian and Chinese ([387c4c0](https://github.com/JigSawFr/boreale-ha/commit/387c4c02740aa20e74670fc22be4f549e008a775))
* **image:** the icon of the game being played ([387c4c0](https://github.com/JigSawFr/boreale-ha/commit/387c4c02740aa20e74670fc22be4f549e008a775))
* **init:** Boréale for Nintendo Switch, domain boreale, taking over playguard ([#41](https://github.com/JigSawFr/boreale-ha/issues/41)) ([0035a13](https://github.com/JigSawFr/boreale-ha/commit/0035a13044e754df1e0e432786ea2d0613de3b70))
* **native:** the console's answers, triggers and conditions, Assist, update, game icon, activity, 14 languages ([#33](https://github.com/JigSawFr/boreale-ha/issues/33)) ([387c4c0](https://github.com/JigSawFr/boreale-ha/commit/387c4c02740aa20e74670fc22be4f549e008a775))
* **orders:** a refused order fails with the console's reason, and a refusal that comes later raises a notification ([387c4c0](https://github.com/JigSawFr/boreale-ha/commit/387c4c02740aa20e74670fc22be4f549e008a775))
* **repairs:** the settings that refuse orders as repairs, the console's events in the logbook, the device's diagnostics ([387c4c0](https://github.com/JigSawFr/boreale-ha/commit/387c4c02740aa20e74670fc22be4f549e008a775))
* **site:** ha.boreale.dev, the integration's site in fifteen languages ([#43](https://github.com/JigSawFr/boreale-ha/issues/43)) ([a7e5c2b](https://github.com/JigSawFr/boreale-ha/commit/a7e5c2b4832de0f6ffcafadf2dfc5f08e4b71c57))
* **update:** PlayGuard's version against its latest release ([387c4c0](https://github.com/JigSawFr/boreale-ha/commit/387c4c02740aa20e74670fc22be4f549e008a775))


### 🐞 Bug Fixes

* **coordinator:** a document of a newer schema is no longer read ([#38](https://github.com/JigSawFr/boreale-ha/issues/38)) ([cfd748e](https://github.com/JigSawFr/boreale-ha/commit/cfd748e053a25f90348f16ecb3ca9383301edab3))
* **release:** the pre-release found from the release PR's branch ([#36](https://github.com/JigSawFr/boreale-ha/issues/36)) ([9fea093](https://github.com/JigSawFr/boreale-ha/commit/9fea09349e0ffc902dc5fc017c79b788db1f81d4))
* **services:** the playguard.* actions no longer answer, nothing of the old integration kept ([#44](https://github.com/JigSawFr/boreale-ha/issues/44)) ([9231826](https://github.com/JigSawFr/boreale-ha/commit/92318268635762443f11f3fb1d6c217515edaab0))


### 📚 Documentation

* **readme:** the READMEs and CONTRIBUTING caught up with what the integration does ([#37](https://github.com/JigSawFr/boreale-ha/issues/37)) ([ce9c956](https://github.com/JigSawFr/boreale-ha/commit/ce9c9562ce418d1118432728397b5cb67bf5cb55))

## [0.8.0](https://github.com/JigSawFr/playguard-ha/compare/v0.7.0...v0.8.0) (2026-10-26)


### 🚀 Features

* **entities:** Firmware and Atmosphère off by default, as on the console ([#31](https://github.com/JigSawFr/playguard-ha/issues/31)) ([710e65e](https://github.com/JigSawFr/playguard-ha/commit/710e65ee21e119c9b2fa0fcad799fdd500d5692e))

## [0.7.0](https://github.com/JigSawFr/playguard-ha/compare/v0.6.0...v0.7.0) (2026-10-26)


### 🚀 Features

* **accounts:** a play time sensor per account, today and this week ([#28](https://github.com/JigSawFr/playguard-ha/issues/28)) ([073b51e](https://github.com/JigSawFr/playguard-ha/commit/073b51e09927893b491d452e6c4ae18a5002e98d))
* **blueprints:** still playing after bedtime, and an evening summary ([#30](https://github.com/JigSawFr/playguard-ha/issues/30)) ([b79557f](https://github.com/JigSawFr/playguard-ha/commit/b79557f673441e1af4c22930826723a7b4a98712))
* **calendar:** the play sessions as a calendar ([#29](https://github.com/JigSawFr/playguard-ha/issues/29)) ([723dd39](https://github.com/JigSawFr/playguard-ha/commit/723dd39326a4ef6fa3fe8b5396b36262422b7bdf))
* **device:** a 10-minute warning blueprint, a repair for an older agent, truer agent and play ends ([#26](https://github.com/JigSawFr/playguard-ha/issues/26)) ([9274447](https://github.com/JigSawFr/playguard-ha/commit/927444744cd4f48d0a3625f0b84b2b8f2c924b98))


### 🐞 Bug Fixes

* **availability:** keep the controls while the console sleeps ([#24](https://github.com/JigSawFr/playguard-ha/issues/24)) ([61d3a68](https://github.com/JigSawFr/playguard-ha/commit/61d3a6814e688c14d8618bdabeeba21682546dd2))
* **week:** count today's play since PlayGuard last wrote the week ([#23](https://github.com/JigSawFr/playguard-ha/issues/23)) ([008274a](https://github.com/JigSawFr/playguard-ha/commit/008274a8a64a067ef54962547728da8ff6846697))
* **week:** move the week on from the agent's play log and finished days, accounts included ([#27](https://github.com/JigSawFr/playguard-ha/issues/27)) ([824ac5b](https://github.com/JigSawFr/playguard-ha/commit/824ac5b1b7c1c198adc07f1db7b6ce00e5332765))

## [0.6.0](https://github.com/JigSawFr/playguard-ha/compare/v0.5.0...v0.6.0) (2026-10-26)


### 🚀 Features

* **brand:** Aurore's aurora, a house for an icon, and a README with screenshots ([#22](https://github.com/JigSawFr/playguard-ha/issues/22)) ([4ccdb3e](https://github.com/JigSawFr/playguard-ha/commit/4ccdb3e3197227438e8c5d0cc8135228866a2a0c))
* **events:** a game started or stopped, 10 minutes left, games blocked ([#21](https://github.com/JigSawFr/playguard-ha/issues/21)) ([2c160ef](https://github.com/JigSawFr/playguard-ha/commit/2c160ef4fe3746ccf942484d5d6d83d49daf428f))
* **sensors:** each account's play time, and when play ends ([#19](https://github.com/JigSawFr/playguard-ha/issues/19)) ([3500ba6](https://github.com/JigSawFr/playguard-ha/commit/3500ba6e013696854bbec97bc478add511d12148))


### 📚 Documentation

* **readme:** links that work in HACS, how to get an update at once, the profile in effect ([#18](https://github.com/JigSawFr/playguard-ha/issues/18)) ([d40f3df](https://github.com/JigSawFr/playguard-ha/commit/d40f3df203f30f9565b7c45417be954ec7eadd9d))

## [0.5.0](https://github.com/JigSawFr/playguard-ha/compare/v0.4.0...v0.5.0) (2026-10-26)


### ⚠ BREAKING CHANGES

* **entities:** Unlocked, Turn parental controls back on and Temporarily unlocked are gone, replaced by the lock Parental controls; Time is up is named Playing blocked (its entity id stays); Used screen time and each day's limit are disabled by default for new entries.

### 🚀 Features

* **entities:** the console as Nintendo names it, a lock for parental controls, what PlayGuard publishes, platinum ([#16](https://github.com/JigSawFr/playguard-ha/issues/16)) ([a6ad3fe](https://github.com/JigSawFr/playguard-ha/commit/a6ad3fec8ed914345eaba7406c5bfc78ef60f4a0))

## [0.4.0](https://github.com/JigSawFr/playguard-ha/compare/v0.3.0...v0.4.0) (2026-10-25)


### ⚠ BREAKING CHANGES

* **entities:** the sensors "Play time · <game>" and the option "Game sensors" are removed; an automation on one of them reads the games attribute instead.

### ⚠️ Changes

* **entities:** no sensor per game, every game stays on one entity ([#14](https://github.com/JigSawFr/playguard-ha/issues/14)) ([3830d8f](https://github.com/JigSawFr/playguard-ha/commit/3830d8f27c5d457ea013e040580b2859f01319db))

## [0.3.0](https://github.com/JigSawFr/playguard-ha/compare/v0.2.0...v0.3.0) (2026-10-25)


### 🚀 Features

* **blueprints:** time is up with extra time from the notification, extra time on any trigger, a bedtime reminder, a weekly summary ([72465eb](https://github.com/JigSawFr/playguard-ha/commit/72465eb262a8c66416b09fe94ee0290616fe9de4))
* **config-flow:** adding a console by hand lists the consoles found on the broker ([72465eb](https://github.com/JigSawFr/playguard-ha/commit/72465eb262a8c66416b09fe94ee0290616fe9de4))
* **entities:** a sensor only for the games played lately (an option: none, recent, every game), and every game listed on Games installed ([72465eb](https://github.com/JigSawFr/playguard-ha/commit/72465eb262a8c66416b09fe94ee0290616fe9de4))
* **entities:** the sensors keep their last values while the console sleeps ([#11](https://github.com/JigSawFr/playguard-ha/issues/11)) ([f087913](https://github.com/JigSawFr/playguard-ha/commit/f0879136da7b8b93f59305176619dc61e2a85819))
* **entities:** what few dashboards need is off by default, as in PlayGuard's own discovery ([72465eb](https://github.com/JigSawFr/playguard-ha/commit/72465eb262a8c66416b09fe94ee0290616fe9de4))


### 📚 Documentation

* **readme:** a family dashboard example ([72465eb](https://github.com/JigSawFr/playguard-ha/commit/72465eb262a8c66416b09fe94ee0290616fe9de4))

## [0.2.0](https://github.com/JigSawFr/playguard-ha/compare/v0.1.0...v0.2.0) (2026-10-25)


### 🚀 Features

* **entities:** the console's information and one sensor per game ([#3](https://github.com/JigSawFr/playguard-ha/issues/3)) ([8263a4e](https://github.com/JigSawFr/playguard-ha/commit/8263a4efd7ecc1e2959565f530015a3b56a4f969))

## 0.1.0 (2026-10-25)


### 🚀 Features

* **integration:** the PlayGuard integration — consoles found on the broker, entities, statistics, services ([#1](https://github.com/JigSawFr/playguard-ha/issues/1)) ([1a206d8](https://github.com/JigSawFr/playguard-ha/commit/1a206d8447479e534bc57122dc802ba2b24aca5f))
