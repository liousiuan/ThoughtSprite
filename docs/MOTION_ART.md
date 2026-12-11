# 动作图集

为银霜龙族六个等级各画了九张独立动作帧。每个等级以自己的原立绘为参考，用 ImageGen 的参考图编辑模式生成一张透明的 3×3 原稿。动作图集保存在 `assets/characters/frost_dragon/motion/level-01.png` 至 `level-06.png`。原立绘保存在上一级目录。 [原立绘与动作对照](../assets/previews/motion-poses.jpg)

| 行 | 从左到右 |
| --- | --- |
| 1 | 右转、背面、左转 |
| 2 | 屈膝预备、抱膝腾空、鞠躬 |
| 3 | 收翼、半展翼、全展翼 |

`scripts/prepare_motion.py` 将透明原稿裁成独立姿势，按各级原立绘的比例缩放后重新打包。`motion/manifest.json` 保存裁切坐标、脚底锚点和参考立绘的 SHA-256。

## 生成提示

每一级的提示开头如下，后接同一段动作要求。

- `Asset: Level 1 of the ThoughtSprite frost dragon from the attached reference, very short sleepy original chibi, tiny bat wings and white dress.`
- `Asset: Level 2 of the ThoughtSprite frost dragon from the attached reference, chibi young adult dragon woman, slightly taller than the baby form, lilac small bat wings.`
- `Asset: Level 3 of the ThoughtSprite frost dragon from the attached reference, chibi young adult dragon woman, medium wings and a few purple stars.`
- `Asset: Level 4 of the ThoughtSprite frost dragon from the attached reference, slender adult anime dragon woman with lavender bat wings and elaborate white dress.`
- `Asset: Level 5 of the ThoughtSprite frost dragon from the attached reference, adult anime dragon woman with large white-lavender bat wings, main halo and purple crystals.`
- `Asset: Level 6 of the ThoughtSprite frost dragon from the attached reference, adult anime dragon woman with radiating multifaceted amethyst crystal wings, large star halo and layered white gown.`

```text
Create one transparent production sprite contact sheet for the SAME heroine from the input, re-illustrated in new poses, retaining face, silvery lavender hair, horns, rosette hair ornament, original gown, tail, and unique wing design from the supplied form reference. Square canvas exactly 3 columns by 3 equal rows, nine isolated full-body sprites, one centered in each equal cell, strictly no overlap between cells, clear 8% transparent padding inside EVERY cell on all sides, including wing tips and feet. Consistent illustration scale and empty backdrop across all 9. No dividing lines, text, numbers, sample layout, decorations outside a sprite, checkerboard, floor, extra people. Polished detailed clean anime art, white and lilac dye palette, crisp contour, bright legible on dark or light desktops. Row 1 left to right: character physically turning 3/4 toward her right, full back view showing back of hair/dress and no face, character physically turning 3/4 toward her left. Each viewpoint independently hand-drawn with proper perspective, no mirrored front. Row 2: forward-facing bent-knee preparing to jump with arms lowered; midair tucked knees with arms open and dress and hair swept upward naturally; sincere deep forward bow, torso clearly bent at waist, head dropped, hands gently joined, shoulders and dress following that posture. Row 3: frontal poised for takeoff with both wings slightly tucked at the shoulders; frontal mid-opening with both wings halfway extended and arms opening; frontal hovering with both wings fully extended in a strong upward V and arms opening, toes pointed downward. Transparent sprite sheet. Arrange the nine full bodies precisely as listed. Preserve original character identity and form-specific proportions, clothes, ornamentation and actual wings.
```


## 0.7.3 的思考、挥手和庆祝

通过内置 ImageGen，以每级原立绘为参考制作三个手势。两组 RGBA 源图保存在 `assets/original/gestures-1-3.png` 和 `assets/original/gestures-4-6.png`。运行 `scripts/prepare_gestures.py` 可将素材裁切、对齐脚底和打包到 `assets/characters/frost_dragon/gestures/`。 [动作一览](../assets/previews/gestures-073.webp)

两组使用同一个提示，再加入各组的形态细节。

```text
Production sprite artwork. Make a true transparent RGBA sprite sheet, square canvas, EXACT 3 columns and 3 rows, nine isolated full-body illustrations, ample empty border in each even cell, absolutely no overlap. Each column is the same specific heroine form as its corresponding input reference image, in left-to-right input order. Maintain face, silhouette, relative height proportions, horns, silver-lavender hair, rosette, sleeves, tail, dress and the exact type of wings from that column's reference. Match the delicate inked detailed Japanese 2D anime chibi game art in the references, full figure in each cell, feet always visible, same full-body scale and pose anchors throughout each column. Gentle and modest heroine. Top row THINKING: clear contemplative gesture, one index finger against underside of chin, other hand supporting the bent elbow, slight head inclination and gaze up, quiet and curious. Middle row WAVE: face front, smile, one hand clearly raised by shoulder with open palm and casually spread fingers, opposite hand rests by hip. Bottom row CELEBRATE: face front with delighted expression, both hands up and head straight, dynamic hair and skirt leaving feet visible and wings gently raised. Fine lilac and silver white tones, cool pale shading. No ground, no blocks, no labels, no typography, no objects behind the sprite, no sample grid. Do not add stars or symbols except details already shown on the same character form's reference.
```

Lv.1–3

```text
Forms progress from ultra-small sleepy chibi to taller chibi; small membranous lavender wings.
```

Lv.4–6

```text
Distinct mature dragon forms: Lv.4 medium membranous wings with no large halo, Lv.5 sweeping membrane wings and delicate top ring, Lv.6 elongated crystal wings and fine circular star halo.
```


## 0.6.1 的历史素材

0.6.2 使用本文前半部分的 0.6.0 动作图集。0.6.1 的左右正侧面使用内置 ImageGen 根据各级原立绘生成，透明源图保存在 `assets/original/motion-profiles-1-3.png` 和 `assets/original/motion-profiles-4-6.png`。当时的动作帧包保留在 `build/source-0.6.1-visuals/transitions/` 及 0.6.1 发行包内。 [0.6.1 播放预览](../assets/previews/motion-061.webp)

归档的 `prepare_motion_transitions.py` 以站姿和脚底对齐相邻画面，再沿两个方向估计形状位移。过渡同时插值轮廓和对应像素。 [OpenCV DIS 光流文档](https://docs.opencv.org/4.13.0/de/d4f/classcv_1_1DISOpticalFlow.html)

### 正侧面图的生成提示

两组均使用以下提示，分别加上对应的形态描述。

```text
Create a genuine transparent RGBA production sprite sheet for a desktop animated dragon woman. Use exactly three equal columns and two equal rows, one isolated full-body sprite centered per cell. Use a wide landscape canvas with plenty of transparent margin on all sides of every sprite, especially between rows and columns. No words, lettering, labels, panels, divisions, floor, shadows cast on a floor, extra people, or background. Each column is the individual character form from the corresponding input reference, in the same order left to right. Show the same height and anatomy for the two sprites in a column. TOP ROW: perfect 90-degree side profile facing SCREEN RIGHT. BOTTOM ROW: perfect 90-degree side profile facing SCREEN LEFT. True side silhouettes: only one eye, nose and lips in profile, only one cheek, one shoulder clearly in front of the other, view of dress and boots entirely from the side. Gaze level, spine upright, both feet near the same horizontal baseline, arms naturally resting at the sides. Preserve the exact reference hair, double horns, flower clip when visible, frosty purple eyes, ornate white and lavender dress and boots, curving dragon tail and the same type of wings. Keep the carefully drawn delicate violet anime linework, folds and white highlights from the refs. Turn the whole character around her own vertical axis in 3D, bringing far limbs and the far wing into natural overlap. Preserve authenticity and modest costuming.
```

#### Lv.1、Lv.2、Lv.3

```text
Left column: Lv.1 very short sleepy chibi with tiny violet bat wings. Middle column: Lv.2 slightly taller chibi with small violet bat wings. Right column: Lv.3 taller chibi with medium pale-violet bat wings, optional faint in-silhouette magic sparks. All three forms represent the same adult character progressively stylized.
```

#### Lv.4、Lv.5、Lv.6

```text
Left column: Lv.4 slender adult with long pale hair, horizontal lavender bat wings and no orbit halo. Middle column: Lv.5 mature graceful adult with large arched translucent lavender bat wings and a delicate oval halo and two little purple crystals. Right column: Lv.6 mature regal adult with very wide radiant sharp faceted lavender crystal wings and a delicate star halo overhead. Keep all the fancy gowns, long hair, and wing types distinct.
```
