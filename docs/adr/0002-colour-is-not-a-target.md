# Colour is not a Target, and the model never sees it

Many things in brewing change a beer's colour, so a figure for it would be a weak guide for a new recipe and might confuse the model, even if the malt colours behind it were accurate. A Brew Request's colour figure is ignored, and neither the Target Profile nor the Generated Recipe, its warnings or the style check states a colour; a named style implies one. The data and database keep their colour values. Adding colour back to the Target Profile would mean rebuilding the training data.
