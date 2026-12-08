# Brew Brain

Generates homebrew beer recipes from a free-form request, by retrieving brewing knowledge and composing a new recipe from it.

## Language

**Brew Request**:
A homebrewer's free-form description of the beer they want. Every detail in it is optional.
_Avoid_: Query, prompt

**Target Profile**:
The whole input given to the model for a Brew Request: its Targets followed by its Candidates.
_Avoid_: Parsed prompt, intent, context

**Target**:
A property the Generated Recipe should have, such as a style, flavor, vital statistic, or required or excluded ingredient. Only required and excluded ingredients are firm.
_Avoid_: Constraint, filter

**Candidate**:
An ingredient, style or Source Recipe retrieved as possible material for the Generated Recipe.
_Avoid_: Evidence, match, citation

**Source Recipe**:
An existing recipe in the collection, used mainly as a guide to recipe format and ingredient amounts.
_Avoid_: Training recipe, template

**Batch Size**:
The volume of beer that goes into the fermenter, 5 US gallons unless stated otherwise.
_Avoid_: Post-boil volume

**Generated Recipe**:
A new, complete recipe composed for a Target Profile, primarily from ingredient data and style guidelines.
_Avoid_: Output, answer, result
