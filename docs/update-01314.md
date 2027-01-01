# Live FiveM reference and daylight saving: 0.13.14

Desktop control was restored after reopening this chat. A local-only FiveM Legacy build 3889 test session was started, and the real 70s sheriff accessory was equipped in game. The fixture was moved out of the hangar to open ground; its camera distance increased to 3.6 m. Actual runtime data confirmed the stock collections mp_m_valentines_02 and Male_Apt01. Case and names are significant: GTA filename namespaces are not interchangeable with FiveM collection identifiers.

Live UI testing found that the Daylight preset was rejected by the workspace-preferences validator. The validator now accepts daylight, and a regression test checks all three presets.

The reference script now hides the original local player while displaying the clone and restores its previous visibility when stopped. This prevents the second character from appearing behind the reference. Source/model files and the original Qbox server configuration are unchanged.

Artifacts: tests/artifacts/gta-legacy-clear-noon-live.jpg and game-reference-live.json. This computer-use capture is a 2293x960 JPEG from a 3440x1440 game view. It is useful for visual inspection but is not eligible for exact pixel-error measurements. Native-size lossless capture, matched pose/projection, game shading and exposure calibration remain unfinished. No 1:1 completion claim is made.
