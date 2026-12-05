# Conformal prediction and calibrated intervals

**Questions this topic answers for the paper:** (1) What coverage guarantee does conformal calibration give, and what does it not? (2) How do group-conditional guarantees relate to TISSUE's grouped calibration? (3) Is conformal calibration already used in single-cell genomics?

## Foundations: marginal coverage
Conformal prediction turns any predictor into one that outputs sets or intervals containing the truth with probability 1-epsilon [shafer2007tutorial]. [angelopoulos2021gentle] presents it as a user-friendly paradigm with explicit non-asymptotic guarantees and no distributional assumptions. For regression, [lei2016distribution] develops full and split conformal inference around any regression estimator, with finite-sample marginal coverage. [barber2021predictive] introduces the jackknife+, which gives coverage guarantees for exchangeable data using leave-one-out predictions, for any algorithm treating training points symmetrically.

*Where this stops short:* these guarantees hold on average over calibration data and test points under exchangeability. *Our difference:* we do not extend the theory. We take TISSUE's calibrated 77% intervals (alpha 0.23) as given and measure empirical coverage of the held-out gene plp1 on the bundled data. The guarantee is stated for the average over calibration draws; [bian2022training] examines training-conditional coverage, where the guarantee is about most draws of the training data. A single run, as here, gives one observed coverage value.

## Conditional and group-conditional coverage
[barber2019limits] shows that exact conditional coverage is impossible without distributional assumptions and explores relaxations. [gibbs2025conformal] builds distribution-free sets with finite-sample guarantees over a spectrum of conditional targets, noting that popular methods guarantee marginal coverage or coverage over prespecified subgroups. This matters because TISSUE calibrates within groups (its kmeans_gene_cell scheme), while the test here is coverage for a gene not used for calibration. A group-wise guarantee on calibration genes does not by itself imply coverage on a held-out gene; the project measures this directly. We do not propose a new grouping or calibration.

## Conformal methods in single-cell genomics
[lopezdecastro2025conformal] applies conformal prediction to cell-type annotation in scRNA-seq, with guarantees free of distributional assumptions. It concerns labels; TISSUE addresses intervals on predicted spatial gene expression, the setting of our reproduction.

## Gaps
The library returned no paper that tests conformal coverage of imputed spatial gene expression independently of TISSUE's authors. The paper should therefore describe the coverage check as a reproduction on bundled data, and rely on the references above only for the meaning of nominal coverage and its limits.
