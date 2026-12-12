-- Gold documentation layer: a plain-English comment on every column, then informational primary and foreign keys.
-- Genie reads these comments, so each says what the value is, its unit, and the words people use for it.
-- Year meaning (Urban Institute codebook): school_year is the year the school year BEGINS, so 2023 means the
-- 2023-24 school year (fall membership counted in fall 2023). school_year_label shows it as text.
-- Informational keys are not enforced by Databricks. They document how tables join.
-- Run after the 010 to 095 gold files.

-- ===== gold.state_year_enrollment =====
COMMENT ON COLUMN gold.state_year_enrollment.state_fips IS 'Federal FIPS code of the state: Virginia = 51, Maryland = 24, District of Columbia = 11. Join key.';
COMMENT ON COLUMN gold.state_year_enrollment.state_name IS 'State name: Virginia, Maryland or District of Columbia (also called DC or Washington DC). DC counts as a state here.';
COMMENT ON COLUMN gold.state_year_enrollment.school_year IS 'Year the school year begins as a number: 2023 means the 2023-24 school year. Fall membership is counted in the fall of this year. Also called year or academic year.';
COMMENT ON COLUMN gold.state_year_enrollment.school_year_label IS 'The school year as text, for example 2023-24.';
COMMENT ON COLUMN gold.state_year_enrollment.total_enrollment IS 'Total public school students in the state in that school year, all grades (pre-kindergarten to grade 12 and ungraded), all agencies. Adult education is not counted (DC reports some adult learners; they are left out in every year). Fall membership headcount. Also called enrollment, students, statewide enrollment.';
COMMENT ON COLUMN gold.state_year_enrollment.schools_reporting IS 'Number of schools that reported an enrollment total that year. It varies from year to year while the student total stays steady.';
COMMENT ON COLUMN gold.state_year_enrollment.kindergarten_enrollment IS 'Number of kindergarten students in the state that year (grade level kindergarten only, not pre-kindergarten).';
COMMENT ON COLUMN gold.state_year_enrollment.prior_year_enrollment IS 'total_enrollment of the previous school year. Empty for the first year.';
COMMENT ON COLUMN gold.state_year_enrollment.change_from_prior_year IS 'Change in students from the previous school year (headcount). Negative means decline.';
COMMENT ON COLUMN gold.state_year_enrollment.pct_change_from_prior_year IS 'Percent change in students from the previous school year, for example 1.26 means +1.26 percent. Use this when asked about growth or decline unless a headcount is requested.';

-- ===== gold.district_year_enrollment =====
COMMENT ON COLUMN gold.district_year_enrollment.leaid IS 'Federal 7-digit identifier of the school district (also called LEA; Virginia calls it a school division). The first two digits are the state FIPS code. Stable across years even when the name changes. Join key.';
COMMENT ON COLUMN gold.district_year_enrollment.district_name IS 'Official name of the school district, for example Fairfax County Public Schools, Montgomery County Public Schools or District of Columbia Public Schools. Latest name, used for every year. Also called district, school system, LEA, or (in Virginia) school division. Some names exist in more than one state (Montgomery County, Frederick County, Washington County): filter on state_name too. Match people''s short names such as Fairfax with LIKE.';
COMMENT ON COLUMN gold.district_year_enrollment.jurisdiction_type IS 'County, City, Town or Other, taken from the name (Other: for example Alleghany Highlands, Colonial Beach, West Point, District of Columbia Public Schools). Empty for charter districts. Richmond City and Richmond County are different districts, as are Baltimore City and Baltimore County.';
COMMENT ON COLUMN gold.district_year_enrollment.county_name IS 'County or independent city the district is located in, as listed in the federal directory, for example Fairfax County, Alexandria city or Baltimore city.';
COMMENT ON COLUMN gold.district_year_enrollment.state_fips IS 'Federal FIPS code of the state: Virginia = 51, Maryland = 24, District of Columbia = 11.';
COMMENT ON COLUMN gold.district_year_enrollment.state_name IS 'State name: Virginia, Maryland or District of Columbia.';
COMMENT ON COLUMN gold.district_year_enrollment.district_type IS 'Regular or Charter. Charter districts are DC public charter schools, each its own district (local education agency). Virginia and Maryland districts are all Regular.';
COMMENT ON COLUMN gold.district_year_enrollment.school_year IS 'Year the school year begins as a number: 2023 means the 2023-24 school year. Fall membership counted in the fall of this year. Also called year.';
COMMENT ON COLUMN gold.district_year_enrollment.school_year_label IS 'The school year as text, for example 2023-24.';
COMMENT ON COLUMN gold.district_year_enrollment.total_enrollment IS 'Total public school students in the district that school year, all grades (pre-kindergarten to grade 12 and ungraded; adult education is not counted). Fall membership headcount. Also called enrollment, students, headcount. Schools with no reported total are left out of the sum.';
COMMENT ON COLUMN gold.district_year_enrollment.schools_reporting IS 'Number of the district''s schools that reported an enrollment total that year.';
COMMENT ON COLUMN gold.district_year_enrollment.schools_missing_enrollment IS 'Number of the district''s schools with no reported enrollment total that year (their students are not in total_enrollment).';
COMMENT ON COLUMN gold.district_year_enrollment.prior_year_enrollment IS 'total_enrollment of the previous school year for the same district. Empty when there is no previous year.';
COMMENT ON COLUMN gold.district_year_enrollment.change_from_prior_year IS 'Change in students from the previous school year (headcount). Negative means decline. Use for growth in numbers of students.';
COMMENT ON COLUMN gold.district_year_enrollment.pct_change_from_prior_year IS 'Percent change in students from the previous school year, for example 3.5 means +3.5 percent. Use this for growth or shrinkage unless a headcount is requested. For change over several years, compare total_enrollment of the two years.';
COMMENT ON COLUMN gold.district_year_enrollment.large_swing_flag IS 'True when the district''s enrollment changed by 15 percent or more in one year. Such a change can come from a merger or a reporting change (for example Covington City merged into Alleghany Highlands in 2022), not only real growth or decline. The cause is not recorded here.';

-- ===== gold.school_year_profile =====
COMMENT ON COLUMN gold.school_year_profile.ncessch IS 'Federal 12-digit school identifier. A school that changes school district gets a new identifier. Join key.';
COMMENT ON COLUMN gold.school_year_profile.school_name IS 'School name as listed in that school year.';
COMMENT ON COLUMN gold.school_year_profile.leaid IS 'Federal 7-digit identifier of the school''s district or agency in that year.';
COMMENT ON COLUMN gold.school_year_profile.district_name IS 'Latest name of the school''s district or agency, for example Fairfax County Public Schools. Also called school system or (in Virginia) school division.';
COMMENT ON COLUMN gold.school_year_profile.in_school_district IS 'True when the school belongs to a regular or charter school district, the agencies the district tables count. False for regional programs, specialized schools and state-operated agencies (for example technical centers, Governor''s Schools, hospital schools, Maryland''s SEED School, DC youth-services programs).';
COMMENT ON COLUMN gold.school_year_profile.district_type IS 'Regular or Charter: the type of the school''s district. Charter districts are DC public charter schools, each its own district. Empty when the school is not in a school district.';
COMMENT ON COLUMN gold.school_year_profile.state_fips IS 'Federal FIPS code of the state: Virginia = 51, Maryland = 24, District of Columbia = 11.';
COMMENT ON COLUMN gold.school_year_profile.state_name IS 'State name.';
COMMENT ON COLUMN gold.school_year_profile.school_year IS 'Year the school year begins as a number: 2023 means the 2023-24 school year. Also called year.';
COMMENT ON COLUMN gold.school_year_profile.school_year_label IS 'The school year as text, for example 2023-24.';
COMMENT ON COLUMN gold.school_year_profile.school_status IS 'Status of the school at the start of the school year: Open, New, Closed, Reopened, Changed agency, Future (not yet open), and others. Filter to Open, New or Reopened to count operating schools.';
COMMENT ON COLUMN gold.school_year_profile.school_level IS 'School level: Primary, Middle, High, Secondary, Prekindergarten, Other, Not applicable, Missing/not reported.';
COMMENT ON COLUMN gold.school_year_profile.school_type IS 'School type: Regular school, Special education school, Vocational school, Other/alternative school, Reportable program.';
COMMENT ON COLUMN gold.school_year_profile.locale IS 'Degree of urbanization of the school location, for example City, large; Suburb, midsize; Town, remote; Rural, distant. Also called locale or urban-rural category.';
COMMENT ON COLUMN gold.school_year_profile.is_charter IS 'True when the school is a charter school. Virginia has very few (7 in 2024-25); Maryland has about 50, all run within county districts; DC has about 125, nearly half of its schools, each charter its own district.';
COMMENT ON COLUMN gold.school_year_profile.virtual_status IS 'Whether the school is virtual: No, Yes, Virtual with face to face options, Supplemental virtual.';
COMMENT ON COLUMN gold.school_year_profile.title_i_status IS 'Title I status in words. Only filled for school years 2015 to 2021; empty for 2022 to 2024 because the source gives no values.';
COMMENT ON COLUMN gold.school_year_profile.is_title_i_eligible IS 'True when the school is eligible for Title I (targeted assistance or schoolwide), false when it is not. Only filled for school years 2015 to 2021.';
COMMENT ON COLUMN gold.school_year_profile.lowest_grade_offered IS 'Lowest grade the school offers, for example Pre-K, Kindergarten, Grade 6.';
COMMENT ON COLUMN gold.school_year_profile.highest_grade_offered IS 'Highest grade the school offers, for example Grade 5 or Grade 12.';
COMMENT ON COLUMN gold.school_year_profile.total_enrollment IS 'Total students in the school that school year, all grades except adult education (pre-K to 12 and ungraded). Fall membership headcount. Empty when the school did not report. DC adult-education schools show 0.';
COMMENT ON COLUMN gold.school_year_profile.enrollment_status IS 'reported when total_enrollment has a value, missing when the school did not report one.';
COMMENT ON COLUMN gold.school_year_profile.zip IS 'Five-digit ZIP code of the school''s street address in that school year. Links schools to neighborhood (ZIP area) data.';
COMMENT ON COLUMN gold.school_year_profile.latitude IS 'Latitude of the school in that school year (decimal degrees). Empty for a few schools listed before they opened.';
COMMENT ON COLUMN gold.school_year_profile.longitude IS 'Longitude of the school in that school year (decimal degrees, negative = west).';

-- ===== gold.district_year_grade =====
COMMENT ON COLUMN gold.district_year_grade.leaid IS 'Federal 7-digit identifier of the school district. Join key.';
COMMENT ON COLUMN gold.district_year_grade.district_name IS 'Official name of the school district (latest name). Also called district or school system, or (in Virginia) school division.';
COMMENT ON COLUMN gold.district_year_grade.district_type IS 'Regular or Charter (Charter: DC public charter schools, each its own district).';
COMMENT ON COLUMN gold.district_year_grade.state_fips IS 'Federal FIPS code of the state: Virginia = 51, Maryland = 24, District of Columbia = 11.';
COMMENT ON COLUMN gold.district_year_grade.state_name IS 'State name: Virginia, Maryland or District of Columbia.';
COMMENT ON COLUMN gold.district_year_grade.school_year IS 'Year the school year begins as a number: 2023 means the 2023-24 school year. Also called year.';
COMMENT ON COLUMN gold.district_year_grade.school_year_label IS 'The school year as text, for example 2023-24.';
COMMENT ON COLUMN gold.district_year_grade.grade_code IS 'Grade as a number for sorting: -1 pre-kindergarten, 0 kindergarten, 1 to 12 for grades 1 to 12.';
COMMENT ON COLUMN gold.district_year_grade.grade IS 'Grade in words: Pre-K, Kindergarten, Grade 1 to Grade 12.';
COMMENT ON COLUMN gold.district_year_grade.enrollment IS 'Students in that grade in the district that school year. Fall membership headcount. The rows of one district and year add up to the district total.';
COMMENT ON COLUMN gold.district_year_grade.schools_with_grade IS 'Number of the district''s schools that reported students in that grade.';
COMMENT ON COLUMN gold.district_year_grade.prior_year_enrollment IS 'Students in the same grade and district the previous school year.';
COMMENT ON COLUMN gold.district_year_grade.change_from_prior_year IS 'Change in students in that grade from the previous school year (headcount).';
COMMENT ON COLUMN gold.district_year_grade.pct_change_from_prior_year IS 'Percent change in students in that grade from the previous school year.';

-- ===== gold.school_openings_closings =====
COMMENT ON COLUMN gold.school_openings_closings.ncessch IS 'Federal 12-digit school identifier. A school that changes district gets a new identifier (see changed_agency).';
COMMENT ON COLUMN gold.school_openings_closings.school_name IS 'Latest school name.';
COMMENT ON COLUMN gold.school_openings_closings.leaid IS 'Identifier of the school''s district in its last listed year.';
COMMENT ON COLUMN gold.school_openings_closings.district_name IS 'Latest name of the school''s district. Also called school system or (in Virginia) school division.';
COMMENT ON COLUMN gold.school_openings_closings.state_fips IS 'Federal FIPS code of the state: Virginia = 51, Maryland = 24, District of Columbia = 11.';
COMMENT ON COLUMN gold.school_openings_closings.state_name IS 'State name.';
COMMENT ON COLUMN gold.school_openings_closings.first_school_year_listed IS 'First school year (beginning year, 2023 = 2023-24) the school appears in the data, which starts in 2015. Not the opening year: schools can be listed as Future before they open.';
COMMENT ON COLUMN gold.school_openings_closings.last_school_year_listed IS 'Last school year (beginning year) the school appears in the data.';
COMMENT ON COLUMN gold.school_openings_closings.years_listed IS 'Number of school years the school appears in the data.';
COMMENT ON COLUMN gold.school_openings_closings.first_status IS 'Status in the first listed year.';
COMMENT ON COLUMN gold.school_openings_closings.last_status IS 'Status in the last listed year: Open, New, Closed, Reopened, Changed agency, Future.';
COMMENT ON COLUMN gold.school_openings_closings.opened_school_year IS 'School year (beginning year) the school opened: the first year its status is New. Empty for schools already open when the data starts in 2015. To count schools opened per year, group by this column.';
COMMENT ON COLUMN gold.school_openings_closings.reopened_school_year IS 'School year (beginning year) the school reopened after closing, when its status is Reopened.';
COMMENT ON COLUMN gold.school_openings_closings.closed_school_year IS 'School year (beginning year) of a permanent closing: the last listed year, only when the last status is Closed. To count schools closed per year, group by this column. A move to another district is not a closing, but a school that moved can close later and is then counted here (for example Covington High, closed 2023).';
COMMENT ON COLUMN gold.school_openings_closings.had_temporary_closed_status IS 'True when the school shows Closed in some year but appears again later, so it did not permanently close.';
COMMENT ON COLUMN gold.school_openings_closings.changed_agency IS 'True when the school moved to another district and got a new identifier. The move itself is not an opening or a closing. opened_school_year and closed_school_year already account for moves, so do not filter on this column when counting openings or closings.';
COMMENT ON COLUMN gold.school_openings_closings.is_open_in_latest_year IS 'True when the school is listed in the latest school year with status Open, New or Reopened.';

-- ===== gold.district_year_demographics =====
COMMENT ON COLUMN gold.district_year_demographics.leaid IS 'Federal 7-digit identifier of the school district. Join key.';
COMMENT ON COLUMN gold.district_year_demographics.district_name IS 'Official name of the school district (latest name). Also called district or school system, or (in Virginia) school division.';
COMMENT ON COLUMN gold.district_year_demographics.district_type IS 'Regular or Charter (Charter: DC public charter schools, each its own district).';
COMMENT ON COLUMN gold.district_year_demographics.state_fips IS 'Federal FIPS code of the state: Virginia = 51, Maryland = 24, District of Columbia = 11.';
COMMENT ON COLUMN gold.district_year_demographics.state_name IS 'State name: Virginia, Maryland or District of Columbia.';
COMMENT ON COLUMN gold.district_year_demographics.school_year IS 'Year the school year begins as a number: 2023 means the 2023-24 school year. Also called year.';
COMMENT ON COLUMN gold.district_year_demographics.school_year_label IS 'The school year as text, for example 2023-24.';
COMMENT ON COLUMN gold.district_year_demographics.race_code IS 'Race group as a number: 1 White, 2 Black, 3 Hispanic, 4 Asian, 5 American Indian or Alaska Native, 6 Native Hawaiian or other Pacific Islander, 7 Two or more races, 9 Unknown.';
COMMENT ON COLUMN gold.district_year_demographics.race IS 'Race and ethnicity group in words. Also called race, ethnicity, demographic group. Unknown exists for only some schools.';
COMMENT ON COLUMN gold.district_year_demographics.enrollment IS 'Students in that race group in the district that school year (all grades, fall membership headcount). The groups of one district and year add up to the district total.';
COMMENT ON COLUMN gold.district_year_demographics.schools_reporting IS 'Number of the district''s schools that reported students for this group.';
COMMENT ON COLUMN gold.district_year_demographics.pct_of_district_enrollment IS 'This group''s share of the district''s students that year, as a percent from 0 to 100 (for example 12.5 means 12.5 percent). Also called demographic mix, share, composition. The shares of one district and year add up to 100.';

-- ===== gold.district_year_grade_demographics (D-033) =====
COMMENT ON COLUMN gold.district_year_grade_demographics.leaid IS 'Federal 7-digit identifier of the school district. Join key.';
COMMENT ON COLUMN gold.district_year_grade_demographics.district_name IS 'Official name of the school district (latest name). Also called district or school system, or (in Virginia) school division.';
COMMENT ON COLUMN gold.district_year_grade_demographics.district_type IS 'Regular or Charter (Charter: DC public charter schools, each its own district).';
COMMENT ON COLUMN gold.district_year_grade_demographics.state_fips IS 'Federal FIPS code of the state: Virginia = 51, Maryland = 24, District of Columbia = 11.';
COMMENT ON COLUMN gold.district_year_grade_demographics.state_name IS 'State name: Virginia, Maryland or District of Columbia.';
COMMENT ON COLUMN gold.district_year_grade_demographics.school_year IS 'Year the school year begins as a number: 2023 means the 2023-24 school year. Also called year.';
COMMENT ON COLUMN gold.district_year_grade_demographics.school_year_label IS 'The school year as text, for example 2023-24.';
COMMENT ON COLUMN gold.district_year_grade_demographics.grade_code IS 'Grade as a number: -1 pre-kindergarten, 0 kindergarten, 1 to 12, 13 grade 13, 15 ungraded, 999 not specified. Adult education (14) is not counted as enrollment.';
COMMENT ON COLUMN gold.district_year_grade_demographics.grade IS 'Grade in words, for example Kindergarten or Grade 3.';
COMMENT ON COLUMN gold.district_year_grade_demographics.grade_band IS 'School level as a grade range: Pre-K; Elementary (K-5) for kindergarten to grade 5; Middle (6-8); High (9-12); Other for grade 13, ungraded and not specified (adult education is not counted). Also called school level, elementary, middle school, high school. A grade range, not the students of schools called elementary.';
COMMENT ON COLUMN gold.district_year_grade_demographics.race_code IS 'Race group as a number: 1 White, 2 Black, 3 Hispanic, 4 Asian, 5 American Indian or Alaska Native, 6 Native Hawaiian or other Pacific Islander, 7 Two or more races, 9 Unknown.';
COMMENT ON COLUMN gold.district_year_grade_demographics.race IS 'Race and ethnicity group in words. Also called race, ethnicity, demographic group. Unknown exists for only some schools.';
COMMENT ON COLUMN gold.district_year_grade_demographics.enrollment IS 'Students in that grade and race group in the district that school year (fall membership headcount). Sum over grades for a grade band; sum over race groups for the grade total.';
COMMENT ON COLUMN gold.district_year_grade_demographics.schools_reporting IS 'Number of the district''s schools that reported students for this grade and group.';
COMMENT ON COLUMN gold.district_year_grade_demographics.pct_of_grade_enrollment IS 'This group''s share of the district''s students in this one grade that year, as a percent from 0 to 100. For a band (for example elementary), do not average these: sum enrollment by race over the band''s grades and divide by the band''s total.';

-- ===== gold.district_year_measures (D-042) =====
COMMENT ON COLUMN gold.district_year_measures.leaid IS 'Federal 7-digit identifier of the school district. Join key, same as gold.district_year_enrollment.';
COMMENT ON COLUMN gold.district_year_measures.district_name IS 'Official name of the school district (latest name). Some names exist in more than one state: filter on state_name too.';
COMMENT ON COLUMN gold.district_year_measures.district_type IS 'Regular or Charter. Charter districts are DC public charter schools.';
COMMENT ON COLUMN gold.district_year_measures.state_fips IS 'Federal FIPS code of the state: Virginia = 51, Maryland = 24, District of Columbia = 11.';
COMMENT ON COLUMN gold.district_year_measures.state_name IS 'State name: Virginia, Maryland or District of Columbia.';
COMMENT ON COLUMN gold.district_year_measures.school_year IS 'Year the school year begins as a number: 2023 means the 2023-24 school year. Also called year.';
COMMENT ON COLUMN gold.district_year_measures.school_year_label IS 'The school year as text, for example 2023-24.';
COMMENT ON COLUMN gold.district_year_measures.total_enrollment IS 'Total students in the district that school year (same as gold.district_year_enrollment.total_enrollment). The numerator of students_per_teacher.';
COMMENT ON COLUMN gold.district_year_measures.teachers_fte IS 'Teachers in the district, in full-time equivalents (FTE: two half-time teachers count as one), as the district reported to the federal directory. Includes teachers not assigned to one school. Also called teachers, teaching staff, number of teachers. Not salaries or other staff. Empty when the district reported none (most DC charter districts in 2016-17).';
COMMENT ON COLUMN gold.district_year_measures.students_per_teacher IS 'Students per full-time-equivalent teacher: total_enrollment divided by teachers_fte. Also called student-teacher ratio or pupil-teacher ratio. It is NOT class size: it counts all teachers, including specialists and special education teachers, so classes are usually larger. When asked about class size, say the data has no class sizes and offer this instead. Typical values are 11 to 17. For a state or group of districts, divide summed enrollment by summed teachers; do not average the ratios. Check students_per_teacher_suspect.';
COMMENT ON COLUMN gold.district_year_measures.students_per_teacher_suspect IS 'True when students_per_teacher is below 5 or above 30, which comes from a misreported teacher count (mostly small DC charter districts). Mention it when quoting such a value, and leave these rows out of rankings.';
COMMENT ON COLUMN gold.district_year_measures.saipe_children_5_17 IS 'Census estimate (SAIPE) of children aged 5 to 17 who live in the district''s area, wherever they go to school (public, private or home). Not the district''s students. Empty for charter districts, which have no area. The calendar year of the estimate is the year the school year begins.';
COMMENT ON COLUMN gold.district_year_measures.saipe_children_5_17_in_poverty IS 'Census estimate (SAIPE) of children aged 5 to 17 living in the district''s area whose families are below the federal poverty line. Empty for charter districts.';
COMMENT ON COLUMN gold.district_year_measures.saipe_child_poverty_pct IS 'Percent of children aged 5 to 17 living in the district''s area who are in poverty (Census SAIPE), from 0 to 100. Also called child poverty rate, school-age poverty. It describes the area''s children, not the district''s students. Empty for charter districts; for all of DC use District of Columbia Public Schools, whose area is the whole city. For a state or group, divide summed children in poverty by summed children; do not average the percents.';
COMMENT ON COLUMN gold.district_year_measures.saipe_areas IS 'The Census SAIPE area or areas the poverty figures cover. Two areas where a district serves another city or county too, for example Fairfax County with Fairfax City, Greensville County with Emporia City, Williamsburg City with James City County.';

-- ===== gold.school_year_measures (D-042) =====
COMMENT ON COLUMN gold.school_year_measures.ncessch IS 'Federal 12-digit school identifier. Join key, same as gold.school_year_profile.';
COMMENT ON COLUMN gold.school_year_measures.school_name IS 'School name as listed in that school year.';
COMMENT ON COLUMN gold.school_year_measures.leaid IS 'Federal 7-digit identifier of the school''s district or agency in that year.';
COMMENT ON COLUMN gold.school_year_measures.district_name IS 'Latest name of the school''s district or agency.';
COMMENT ON COLUMN gold.school_year_measures.state_fips IS 'Federal FIPS code of the state: Virginia = 51, Maryland = 24, District of Columbia = 11.';
COMMENT ON COLUMN gold.school_year_measures.state_name IS 'State name.';
COMMENT ON COLUMN gold.school_year_measures.school_year IS 'Year the school year begins as a number: 2022 means the 2022-23 school year. Also called year.';
COMMENT ON COLUMN gold.school_year_measures.school_year_label IS 'The school year as text, for example 2022-23.';
COMMENT ON COLUMN gold.school_year_measures.total_enrollment IS 'Total students in the school that school year (same as gold.school_year_profile.total_enrollment).';
COMMENT ON COLUMN gold.school_year_measures.meps_poverty_pct IS 'Estimated percent of the school''s students living in poverty (below the federal poverty line), from 0 to 100: MEPS, Model Estimates of Poverty in Schools, by the Urban Institute. Also called school poverty rate, low-income students, poor students. An estimate, comparable across states and years. Only for school years 2015 to 2022 (2015-16 to 2022-23); empty for 2023 and 2024. Empty for schools with no students. Use this, not the lunch counts, for poverty questions, and quote meps_poverty_se with it.';
COMMENT ON COLUMN gold.school_year_measures.meps_poverty_se IS 'Standard error of meps_poverty_pct, in percentage points. The true value is likely within about 2 standard errors either way, so a difference smaller than that between two schools is not meaningful.';
COMMENT ON COLUMN gold.school_year_measures.meps_poverty_percentile IS 'National percentile of meps_poverty_pct among all US public schools, weighted by students (0 to 100). 90 means more poverty than schools enrolling 90 percent of US students.';
COMMENT ON COLUMN gold.school_year_measures.lunch_program IS 'National School Lunch Program status as reported, for example "Yes under the Community Eligibility Provision (CEP)". Under CEP every student eats free, so the school''s free-lunch counts no longer measure poverty.';
COMMENT ON COLUMN gold.school_year_measures.free_lunch IS 'Students eligible for free lunch, as reported by the state. Not a poverty measure (CEP schools and changing rules) and missing for many states and years: Virginia 2020, Maryland 2016, DC after 2015. Use only to look up one school''s reported number; never for trends, rankings or comparisons. For poverty use meps_poverty_pct.';
COMMENT ON COLUMN gold.school_year_measures.reduced_price_lunch IS 'Students eligible for reduced-price lunch, as reported by the state. Same limits as free_lunch.';
COMMENT ON COLUMN gold.school_year_measures.free_or_reduced_price_lunch IS 'Students eligible for free or reduced-price lunch (FRL, FARMS), as reported by the state. Same limits as free_lunch.';
COMMENT ON COLUMN gold.school_year_measures.direct_certification IS 'Students directly certified for free meals (through SNAP, TANF and similar programs), as reported by the state. Reported only in some years: Virginia from 2022, Maryland fully from 2019, DC from 2016. Never for trends or comparisons.';

-- ===== gold.dmv_jurisdiction =====
COMMENT ON COLUMN gold.dmv_jurisdiction.county_fips IS 'Five-digit federal FIPS code of the county or independent city (state + county), for example 51059 for Fairfax County. Join key; matches gold.area_profile.county_fips.';
COMMENT ON COLUMN gold.dmv_jurisdiction.jurisdiction_name IS 'Name of the jurisdiction as the Census Bureau writes it, for example Fairfax County, Fairfax city, Baltimore city or District of Columbia. Virginia''s independent cities are separate from the county of the same name (Fairfax city is not part of Fairfax County).';
COMMENT ON COLUMN gold.dmv_jurisdiction.jurisdiction_type IS 'County, City (an independent city: Baltimore and the Virginia cities) or District (DC).';
COMMENT ON COLUMN gold.dmv_jurisdiction.state_fips IS 'Federal FIPS code of the state: Virginia = 51, Maryland = 24, District of Columbia = 11.';
COMMENT ON COLUMN gold.dmv_jurisdiction.state_name IS 'State name: Virginia, Maryland or District of Columbia.';
COMMENT ON COLUMN gold.dmv_jurisdiction.districts IS 'Number of school districts that serve the jurisdiction (DC: DC Public Schools plus each public charter school district that existed from 2015-16 to 2024-25).';
COMMENT ON COLUMN gold.dmv_jurisdiction.charter_districts IS 'Number of those districts that are DC public charter school districts (0 outside DC).';
COMMENT ON COLUMN gold.dmv_jurisdiction.district_names IS 'The districts that serve the jurisdiction, for example Fairfax County Public Schools. Fairfax city is served by Fairfax County Public Schools. DC lists DC Public Schools and the number of public charter school districts.';
COMMENT ON COLUMN gold.dmv_jurisdiction.district_leaids IS 'Federal 7-digit IDs (leaid) of those districts, as a list. Join to the district tables with array_contains(district_leaids, leaid).';

-- ===== gold.school_neighborhood_poverty =====
COMMENT ON COLUMN gold.school_neighborhood_poverty.ncessch IS 'Federal 12-digit school identifier. Join key.';
COMMENT ON COLUMN gold.school_neighborhood_poverty.school_name IS 'School name in its latest school year of the period.';
COMMENT ON COLUMN gold.school_neighborhood_poverty.leaid IS 'Federal 7-digit identifier of the school''s district or agency in its latest school year of the period.';
COMMENT ON COLUMN gold.school_neighborhood_poverty.district_name IS 'Latest name of the school''s district or agency.';
COMMENT ON COLUMN gold.school_neighborhood_poverty.state_fips IS 'Federal FIPS code of the state: Virginia = 51, Maryland = 24, District of Columbia = 11.';
COMMENT ON COLUMN gold.school_neighborhood_poverty.state_name IS 'State name.';
COMMENT ON COLUMN gold.school_neighborhood_poverty.period IS 'Period as text: 2015-2019 (the early period: ACS 2015-2019, school years 2015-16 to 2019-20) or 2020-2024 (the late period: ACS 2020-2024, school years 2020-21 to 2024-25). The two do not overlap, so they can be compared. Join key.';
COMMENT ON COLUMN gold.school_neighborhood_poverty.school_years_label IS 'The school years of the period as text: 2015-16 to 2019-20 or 2020-21 to 2024-25.';
COMMENT ON COLUMN gold.school_neighborhood_poverty.school_years_in_period IS 'Number of the period''s school years the school is listed in (1 to 5).';
COMMENT ON COLUMN gold.school_neighborhood_poverty.tract_geoid IS '11-digit census tract (state, county, tract) the school sits in, in its latest school year of the period: a 2010 tract for 2015-2019, a 2020 tract for 2020-2024 (as ACS publishes them). Placed by the Urban Institute from the school''s address; 2024-25 schools new that year by the Census geocoder.';
COMMENT ON COLUMN gold.school_neighborhood_poverty.tract_county_fips IS 'Five-digit FIPS code of the county or independent city the tract is in. Can differ from the school''s district (a school near a county line).';
COMMENT ON COLUMN gold.school_neighborhood_poverty.tract_name IS 'The Census Bureau''s name of the tract, for example Census Tract 4001; Arlington County; Virginia.';
COMMENT ON COLUMN gold.school_neighborhood_poverty.tract_school_year IS 'The school year (beginning year) the tract is taken from: the school''s latest year in the period.';
COMMENT ON COLUMN gold.school_neighborhood_poverty.tracts_in_period IS 'Number of different tracts the school sat in during the period. Above 1 when the school moved or its location was corrected.';
COMMENT ON COLUMN gold.school_neighborhood_poverty.tract_poverty_universe IS 'Residents of the tract whose poverty status is known (ACS 5-year; leaves out people in college dormitories, prisons and similar group quarters).';
COMMENT ON COLUMN gold.school_neighborhood_poverty.tract_below_poverty IS 'Residents of the tract below the federal poverty line (ACS 5-year, table B17001).';
COMMENT ON COLUMN gold.school_neighborhood_poverty.tract_poverty_pct IS 'Percent of the tract''s residents below the federal poverty line, 0 to 100 (ACS 5-year estimate for the period). Also called neighborhood poverty or school neighborhood poverty. Describes the area around the school, not its students: for students in poverty use gold.school_year_measures.meps_poverty_pct. Quote tract_poverty_pct_moe with it.';
COMMENT ON COLUMN gold.school_neighborhood_poverty.tract_poverty_pct_moe IS 'Margin of error of tract_poverty_pct in percentage points (90% confidence): the true value is likely within this many points either way.';
COMMENT ON COLUMN gold.school_neighborhood_poverty.tract_poverty_reliability IS 'Reliability of tract_poverty_pct, from its margin of error in percentage points: reliable (under 5), use_with_caution (5 to 10), unreliable (10 or more), no_estimate (no residents to compute it from). Leave unreliable values out of comparisons and correlations.';

-- ===== gold.area_profile =====
COMMENT ON COLUMN gold.area_profile.zcta IS 'Five-digit ZIP Code Tabulation Area (ZCTA, 2020): the Census Bureau''s area for a residential ZIP code, usually the same digits as the ZIP code. Also called ZIP, ZIP code or ZIP area. PO-box and single-building ZIP codes have none. Join key.';
COMMENT ON COLUMN gold.area_profile.period IS 'Period as text: 2015-2019 (the early period: ACS 2015-2019, school years 2015-16 to 2019-20) or 2020-2024 (the late period: ACS 2020-2024, school years 2020-21 to 2024-25). The two do not overlap, so they can be compared. Join key.';
COMMENT ON COLUMN gold.area_profile.school_years_label IS 'The school years of the period as text: 2015-16 to 2019-20 or 2020-21 to 2024-25.';
COMMENT ON COLUMN gold.area_profile.state_fips IS 'FIPS code of the state where most of the ZIP area''s 2020 residents live: 51 Virginia, 24 Maryland, 11 District of Columbia. ZIP areas can cross state lines.';
COMMENT ON COLUMN gold.area_profile.state_name IS 'State where most of the ZIP area''s 2020 residents live.';
COMMENT ON COLUMN gold.area_profile.county_fips IS 'Five-digit FIPS code of the county or independent city where most of the ZIP area''s 2020 residents live. Join to gold.dmv_jurisdiction.';
COMMENT ON COLUMN gold.area_profile.county_name IS 'County or independent city where most of the ZIP area''s 2020 residents live, for example Fairfax County, Alexandria city or District of Columbia.';
COMMENT ON COLUMN gold.area_profile.in_dmv_region IS 'True when more than half of the ZIP area''s 2020 residents live in the 23 DMV jurisdictions (gold.dmv_jurisdiction: DC and the nearby Maryland and Virginia counties and cities). Use it for questions about the DMV, the DC area or the Washington region.';
COMMENT ON COLUMN gold.area_profile.dmv_resident_share IS 'Share (0 to 1) of the ZIP area''s 2020 residents who live in the 23 DMV jurisdictions.';
COMMENT ON COLUMN gold.area_profile.population_2020 IS 'Residents of the ZIP area in the 2020 Census (a full count, not an estimate), all states.';
COMMENT ON COLUMN gold.area_profile.boundary_changed IS 'True when the ZIP area''s boundary changed noticeably in 2020: under 95% of its 2020 residents lived in the 2010 ZIP area with the same code. Its 2015-2019 values are converted from 2010 ZIP areas and compare less well across periods.';
COMMENT ON COLUMN gold.area_profile.same_code_share IS 'Share (0 to 1) of the ZIP area''s 2020 residents who were in the 2010 ZIP area with the same code.';
COMMENT ON COLUMN gold.area_profile.acs_converted_from_2010 IS 'True for 2015-2019 rows: ACS published 2015-2019 on 2010 ZIP areas, so the values are converted to the 2020 ZIP area by where its 2020 residents lived (counts spread, medians averaged). An approximation, closest when boundary_changed is false.';
COMMENT ON COLUMN gold.area_profile.acs_population IS 'Residents of the ZIP area (ACS 5-year estimate for the period).';
COMMENT ON COLUMN gold.area_profile.acs_population_moe IS 'Margin of error of acs_population (90% confidence).';
COMMENT ON COLUMN gold.area_profile.dollar_year_as_published IS 'Dollar year of the _as_published columns: 2019 for 2015-2019, 2024 for 2020-2024.';
COMMENT ON COLUMN gold.area_profile.poverty_universe IS 'Residents whose poverty status is known (ACS 5-year), the base of poverty_pct.';
COMMENT ON COLUMN gold.area_profile.occupied_units IS 'Occupied homes, that is households (ACS 5-year), the base of owner_occupied_pct and renter_occupied_pct.';
COMMENT ON COLUMN gold.area_profile.zillow_home_value IS 'Typical home value in the ZIP code: the Zillow Home Value Index (all homes, middle third of values) averaged over the months of the period. In dollars of each month, NOT adjusted for prices, unlike the ACS dollars. Empty when Zillow had under 12 months in the period. Credit: Zillow Research. Neutral fact only: never use it to say where to buy or live.';
COMMENT ON COLUMN gold.area_profile.zillow_months IS 'Months of the period (out of 60) with a Zillow value.';
COMMENT ON COLUMN gold.area_profile.zillow_status IS 'complete (all 60 months), partial (12 to 59 months, value shown), too_few (1 to 11 months, no value), none (no month), not_covered (Zillow does not cover the ZIP code).';
COMMENT ON COLUMN gold.area_profile.schools IS 'Number of public schools with students whose address ZIP code is in this ZIP area, in any school year of the period.';
COMMENT ON COLUMN gold.area_profile.students_per_year IS 'Students in those schools, averaged over the period''s school years (fall membership). Students attend schools by attendance zone, not by ZIP code, so this is not the number of children living in the ZIP area.';
COMMENT ON COLUMN gold.area_profile.meps_poverty_pct_avg IS 'Average estimated percent of students in poverty (MEPS) of those schools, weighted by students, 0 to 100. MEPS ends with 2022-23, so the late period covers 2020-21 to 2022-23 only (see meps_first_school_year, meps_last_school_year).';
COMMENT ON COLUMN gold.area_profile.meps_students_covered_pct IS 'Percent of the schools'' students in school-years with an MEPS estimate, counting only the school years MEPS publishes (up to 2022-23): in the late period, 2020-21 to 2022-23. Empty when the ZIP area''s schools have no students in those years.';
COMMENT ON COLUMN gold.area_profile.meps_first_school_year IS 'First school year (beginning year) in meps_poverty_pct_avg.';
COMMENT ON COLUMN gold.area_profile.meps_last_school_year IS 'Last school year (beginning year) in meps_poverty_pct_avg: 2022 at most.';
COMMENT ON COLUMN gold.area_profile.tract_poverty_pct_avg IS 'Average neighborhood poverty of those schools: the percent of residents below the poverty line in each school''s census tract (gold.school_neighborhood_poverty), weighted by students.';
COMMENT ON COLUMN gold.area_profile.students_white_pct IS 'Percent of the students in the ZIP area''s schools (those counted in schools) who are White, not Hispanic or Latino, 0 to 100, over the period''s school years (CCD fall membership, all grades; students whose race is not reported are left out). A count, not an estimate: no margin of error. Compare with the residents'' share in the matching _pct column; students attend schools by attendance zone, so the two can differ.';
COMMENT ON COLUMN gold.area_profile.students_black_pct IS 'Percent of the students in the ZIP area''s schools (those counted in schools) who are Black or African American, not Hispanic or Latino, 0 to 100, over the period''s school years (CCD fall membership, all grades; students whose race is not reported are left out). A count, not an estimate: no margin of error. Compare with the residents'' share in the matching _pct column; students attend schools by attendance zone, so the two can differ.';
COMMENT ON COLUMN gold.area_profile.students_hispanic_pct IS 'Percent of the students in the ZIP area''s schools (those counted in schools) who are Hispanic or Latino, of any race, 0 to 100, over the period''s school years (CCD fall membership, all grades; students whose race is not reported are left out). A count, not an estimate: no margin of error. Compare with the residents'' share in the matching _pct column; students attend schools by attendance zone, so the two can differ.';
COMMENT ON COLUMN gold.area_profile.students_asian_pct IS 'Percent of the students in the ZIP area''s schools (those counted in schools) who are Asian, not Hispanic or Latino, 0 to 100, over the period''s school years (CCD fall membership, all grades; students whose race is not reported are left out). A count, not an estimate: no margin of error. Compare with the residents'' share in the matching _pct column; students attend schools by attendance zone, so the two can differ.';
COMMENT ON COLUMN gold.area_profile.students_other_or_multiple_pct IS 'Percent of the students in the ZIP area''s schools (those counted in schools) who are American Indian or Alaska Native, Native Hawaiian or Pacific Islander, or two or more races, not Hispanic or Latino, 0 to 100, over the period''s school years (CCD fall membership, all grades; students whose race is not reported are left out). A count, not an estimate: no margin of error. Compare with the residents'' share in the matching _pct column; students attend schools by attendance zone, so the two can differ.';
COMMENT ON COLUMN gold.area_profile.median_household_income IS 'Median household income (ACS 5-year), in 2024 dollars for both periods (2015-2019 converted with the R-CPI-U-RS price index). Use this to compare periods. Empty when the Census Bureau had too few cases (see the _note column).';
COMMENT ON COLUMN gold.area_profile.median_household_income_moe IS 'Margin of error of median_household_income in 2024 dollars (90% confidence).';
COMMENT ON COLUMN gold.area_profile.median_household_income_reliability IS 'Reliability of median_household_income, from its coefficient of variation (margin of error / 1.645 / value): reliable (under 15%), use_with_caution (15 to 30%, or no margin of error published), unreliable (30% or more), no_estimate (no value). Leave unreliable values out of comparisons and correlations.';
COMMENT ON COLUMN gold.area_profile.median_household_income_note IS 'Why median_household_income is empty or limited: not_computed (too few cases), top_coded (the Census Bureau''s highest value, meaning that much or more), bottom_coded (its lowest value, that much or less), moe_not_computed or moe_open_interval (no margin of error). Empty when the value is ordinary.';
COMMENT ON COLUMN gold.area_profile.median_household_income_as_published IS 'The median household income in the dollars the Census Bureau published it in (dollar_year_as_published), not adjusted.';
COMMENT ON COLUMN gold.area_profile.median_gross_rent IS 'Median monthly gross rent, rent plus utilities (ACS 5-year), in 2024 dollars for both periods (2015-2019 converted with the R-CPI-U-RS price index). Use this to compare periods. Empty when the Census Bureau had too few cases (see the _note column).';
COMMENT ON COLUMN gold.area_profile.median_gross_rent_moe IS 'Margin of error of median_gross_rent in 2024 dollars (90% confidence).';
COMMENT ON COLUMN gold.area_profile.median_gross_rent_reliability IS 'Reliability of median_gross_rent, from its coefficient of variation (margin of error / 1.645 / value): reliable (under 15%), use_with_caution (15 to 30%, or no margin of error published), unreliable (30% or more), no_estimate (no value). Leave unreliable values out of comparisons and correlations.';
COMMENT ON COLUMN gold.area_profile.median_gross_rent_note IS 'Why median_gross_rent is empty or limited: not_computed (too few cases), top_coded (the Census Bureau''s highest value, meaning that much or more), bottom_coded (its lowest value, that much or less), moe_not_computed or moe_open_interval (no margin of error). Empty when the value is ordinary.';
COMMENT ON COLUMN gold.area_profile.median_gross_rent_as_published IS 'The median gross rent in the dollars the Census Bureau published it in (dollar_year_as_published), not adjusted.';
COMMENT ON COLUMN gold.area_profile.median_home_value IS 'Median value of owner-occupied homes, as owners estimate it (ACS 5-year), in 2024 dollars for both periods (2015-2019 converted with the R-CPI-U-RS price index). Use this to compare periods. Empty when the Census Bureau had too few cases (see the _note column).';
COMMENT ON COLUMN gold.area_profile.median_home_value_moe IS 'Margin of error of median_home_value in 2024 dollars (90% confidence).';
COMMENT ON COLUMN gold.area_profile.median_home_value_reliability IS 'Reliability of median_home_value, from its coefficient of variation (margin of error / 1.645 / value): reliable (under 15%), use_with_caution (15 to 30%, or no margin of error published), unreliable (30% or more), no_estimate (no value). Leave unreliable values out of comparisons and correlations.';
COMMENT ON COLUMN gold.area_profile.median_home_value_note IS 'Why median_home_value is empty or limited: not_computed (too few cases), top_coded (the Census Bureau''s highest value, meaning that much or more), bottom_coded (its lowest value, that much or less), moe_not_computed or moe_open_interval (no margin of error). Empty when the value is ordinary.';
COMMENT ON COLUMN gold.area_profile.median_home_value_as_published IS 'The median home value in the dollars the Census Bureau published it in (dollar_year_as_published), not adjusted.';
COMMENT ON COLUMN gold.area_profile.poverty_pct IS 'Percent of residents below the federal poverty line, 0 to 100 (ACS 5-year). Also called poverty rate.';
COMMENT ON COLUMN gold.area_profile.poverty_pct_moe IS 'Margin of error of poverty_pct in percentage points (90% confidence): the true value is likely within this many points either way.';
COMMENT ON COLUMN gold.area_profile.poverty_reliability IS 'Reliability of poverty_pct, from its margin of error in percentage points: reliable (under 5), use_with_caution (5 to 10), unreliable (10 or more), no_estimate (no residents to compute it from). Leave unreliable values out of comparisons and correlations.';
COMMENT ON COLUMN gold.area_profile.owner_occupied_pct IS 'Percent of households that own their home, 0 to 100 (ACS 5-year). Also called homeownership rate, owners.';
COMMENT ON COLUMN gold.area_profile.owner_occupied_pct_moe IS 'Margin of error of owner_occupied_pct in percentage points (90% confidence): the true value is likely within this many points either way.';
COMMENT ON COLUMN gold.area_profile.owner_occupied_reliability IS 'Reliability of owner_occupied_pct, from its margin of error in percentage points: reliable (under 5), use_with_caution (5 to 10), unreliable (10 or more), no_estimate (no residents to compute it from). Leave unreliable values out of comparisons and correlations.';
COMMENT ON COLUMN gold.area_profile.renter_occupied_pct IS 'Percent of households that rent their home, 0 to 100 (ACS 5-year). Also called renters.';
COMMENT ON COLUMN gold.area_profile.renter_occupied_pct_moe IS 'Margin of error of renter_occupied_pct in percentage points (90% confidence): the true value is likely within this many points either way.';
COMMENT ON COLUMN gold.area_profile.renter_occupied_reliability IS 'Reliability of renter_occupied_pct, from its margin of error in percentage points: reliable (under 5), use_with_caution (5 to 10), unreliable (10 or more), no_estimate (no residents to compute it from). Leave unreliable values out of comparisons and correlations.';
COMMENT ON COLUMN gold.area_profile.white_nh_pct IS 'Percent of residents who are White, not Hispanic or Latino, 0 to 100 (ACS 5-year). Also called White.';
COMMENT ON COLUMN gold.area_profile.white_nh_pct_moe IS 'Margin of error of white_nh_pct in percentage points (90% confidence): the true value is likely within this many points either way.';
COMMENT ON COLUMN gold.area_profile.white_nh_reliability IS 'Reliability of white_nh_pct, from its margin of error in percentage points: reliable (under 5), use_with_caution (5 to 10), unreliable (10 or more), no_estimate (no residents to compute it from). Leave unreliable values out of comparisons and correlations.';
COMMENT ON COLUMN gold.area_profile.black_nh_pct IS 'Percent of residents who are Black or African American, not Hispanic or Latino, 0 to 100 (ACS 5-year). Also called Black.';
COMMENT ON COLUMN gold.area_profile.black_nh_pct_moe IS 'Margin of error of black_nh_pct in percentage points (90% confidence): the true value is likely within this many points either way.';
COMMENT ON COLUMN gold.area_profile.black_nh_reliability IS 'Reliability of black_nh_pct, from its margin of error in percentage points: reliable (under 5), use_with_caution (5 to 10), unreliable (10 or more), no_estimate (no residents to compute it from). Leave unreliable values out of comparisons and correlations.';
COMMENT ON COLUMN gold.area_profile.asian_nh_pct IS 'Percent of residents who are Asian, not Hispanic or Latino, 0 to 100 (ACS 5-year). Also called Asian.';
COMMENT ON COLUMN gold.area_profile.asian_nh_pct_moe IS 'Margin of error of asian_nh_pct in percentage points (90% confidence): the true value is likely within this many points either way.';
COMMENT ON COLUMN gold.area_profile.asian_nh_reliability IS 'Reliability of asian_nh_pct, from its margin of error in percentage points: reliable (under 5), use_with_caution (5 to 10), unreliable (10 or more), no_estimate (no residents to compute it from). Leave unreliable values out of comparisons and correlations.';
COMMENT ON COLUMN gold.area_profile.hispanic_pct IS 'Percent of residents who are Hispanic or Latino, of any race, 0 to 100 (ACS 5-year). Also called Hispanic, Latino.';
COMMENT ON COLUMN gold.area_profile.hispanic_pct_moe IS 'Margin of error of hispanic_pct in percentage points (90% confidence): the true value is likely within this many points either way.';
COMMENT ON COLUMN gold.area_profile.hispanic_reliability IS 'Reliability of hispanic_pct, from its margin of error in percentage points: reliable (under 5), use_with_caution (5 to 10), unreliable (10 or more), no_estimate (no residents to compute it from). Leave unreliable values out of comparisons and correlations.';
COMMENT ON COLUMN gold.area_profile.other_or_multiple_nh_pct IS 'Percent of residents who are not Hispanic or Latino and are American Indian or Alaska Native, Native Hawaiian or Pacific Islander, some other race, or two or more races, 0 to 100 (ACS 5-year). Also called other races, multiracial.';
COMMENT ON COLUMN gold.area_profile.other_or_multiple_nh_pct_moe IS 'Margin of error of other_or_multiple_nh_pct in percentage points (90% confidence): the true value is likely within this many points either way.';
COMMENT ON COLUMN gold.area_profile.other_or_multiple_nh_reliability IS 'Reliability of other_or_multiple_nh_pct, from its margin of error in percentage points: reliable (under 5), use_with_caution (5 to 10), unreliable (10 or more), no_estimate (no residents to compute it from). Leave unreliable values out of comparisons and correlations.';

-- ===== informational primary keys (columns must be NOT NULL first) =====
ALTER TABLE gold.state_year_enrollment ALTER COLUMN state_fips SET NOT NULL;
ALTER TABLE gold.state_year_enrollment ALTER COLUMN school_year SET NOT NULL;
ALTER TABLE gold.state_year_enrollment ADD CONSTRAINT pk_state_year_enrollment PRIMARY KEY (state_fips, school_year);

ALTER TABLE gold.district_year_enrollment ALTER COLUMN leaid SET NOT NULL;
ALTER TABLE gold.district_year_enrollment ALTER COLUMN school_year SET NOT NULL;
ALTER TABLE gold.district_year_enrollment ALTER COLUMN state_fips SET NOT NULL;
ALTER TABLE gold.district_year_enrollment ADD CONSTRAINT pk_district_year_enrollment PRIMARY KEY (leaid, school_year);

ALTER TABLE gold.school_year_profile ALTER COLUMN ncessch SET NOT NULL;
ALTER TABLE gold.school_year_profile ALTER COLUMN school_year SET NOT NULL;
ALTER TABLE gold.school_year_profile ADD CONSTRAINT pk_school_year_profile PRIMARY KEY (ncessch, school_year);

ALTER TABLE gold.district_year_grade ALTER COLUMN leaid SET NOT NULL;
ALTER TABLE gold.district_year_grade ALTER COLUMN school_year SET NOT NULL;
ALTER TABLE gold.district_year_grade ALTER COLUMN grade_code SET NOT NULL;
ALTER TABLE gold.district_year_grade ADD CONSTRAINT pk_district_year_grade PRIMARY KEY (leaid, school_year, grade_code);

ALTER TABLE gold.school_openings_closings ALTER COLUMN ncessch SET NOT NULL;
ALTER TABLE gold.school_openings_closings ADD CONSTRAINT pk_school_openings_closings PRIMARY KEY (ncessch);

ALTER TABLE gold.district_year_demographics ALTER COLUMN leaid SET NOT NULL;
ALTER TABLE gold.district_year_demographics ALTER COLUMN school_year SET NOT NULL;
ALTER TABLE gold.district_year_demographics ALTER COLUMN race_code SET NOT NULL;
ALTER TABLE gold.district_year_demographics ADD CONSTRAINT pk_district_year_demographics PRIMARY KEY (leaid, school_year, race_code);

ALTER TABLE gold.district_year_grade_demographics ALTER COLUMN leaid SET NOT NULL;
ALTER TABLE gold.district_year_grade_demographics ALTER COLUMN school_year SET NOT NULL;
ALTER TABLE gold.district_year_grade_demographics ALTER COLUMN grade_code SET NOT NULL;
ALTER TABLE gold.district_year_grade_demographics ALTER COLUMN race_code SET NOT NULL;
ALTER TABLE gold.district_year_grade_demographics ADD CONSTRAINT pk_district_year_grade_demographics PRIMARY KEY (leaid, school_year, grade_code, race_code);

ALTER TABLE gold.district_year_measures ALTER COLUMN leaid SET NOT NULL;
ALTER TABLE gold.district_year_measures ALTER COLUMN school_year SET NOT NULL;
ALTER TABLE gold.district_year_measures ADD CONSTRAINT pk_district_year_measures PRIMARY KEY (leaid, school_year);

ALTER TABLE gold.school_year_measures ALTER COLUMN ncessch SET NOT NULL;
ALTER TABLE gold.school_year_measures ALTER COLUMN school_year SET NOT NULL;
ALTER TABLE gold.school_year_measures ADD CONSTRAINT pk_school_year_measures PRIMARY KEY (ncessch, school_year);

ALTER TABLE gold.dmv_jurisdiction ALTER COLUMN county_fips SET NOT NULL;
ALTER TABLE gold.dmv_jurisdiction ADD CONSTRAINT pk_dmv_jurisdiction PRIMARY KEY (county_fips);

ALTER TABLE gold.school_neighborhood_poverty ALTER COLUMN ncessch SET NOT NULL;
ALTER TABLE gold.school_neighborhood_poverty ALTER COLUMN period SET NOT NULL;
ALTER TABLE gold.school_neighborhood_poverty ADD CONSTRAINT pk_school_neighborhood_poverty PRIMARY KEY (ncessch, period);

ALTER TABLE gold.area_profile ALTER COLUMN zcta SET NOT NULL;
ALTER TABLE gold.area_profile ALTER COLUMN period SET NOT NULL;
ALTER TABLE gold.area_profile ADD CONSTRAINT pk_area_profile PRIMARY KEY (zcta, period);

-- ===== informational foreign keys =====
ALTER TABLE gold.district_year_enrollment ADD CONSTRAINT fk_district_year_state
  FOREIGN KEY (state_fips, school_year) REFERENCES gold.state_year_enrollment (state_fips, school_year);
ALTER TABLE gold.district_year_grade ADD CONSTRAINT fk_district_year_grade_district
  FOREIGN KEY (leaid, school_year) REFERENCES gold.district_year_enrollment (leaid, school_year);
ALTER TABLE gold.district_year_demographics ADD CONSTRAINT fk_district_year_demographics_district
  FOREIGN KEY (leaid, school_year) REFERENCES gold.district_year_enrollment (leaid, school_year);
ALTER TABLE gold.district_year_grade_demographics ADD CONSTRAINT fk_district_year_grade_demographics_district
  FOREIGN KEY (leaid, school_year) REFERENCES gold.district_year_enrollment (leaid, school_year);
ALTER TABLE gold.district_year_measures ADD CONSTRAINT fk_district_year_measures_district
  FOREIGN KEY (leaid, school_year) REFERENCES gold.district_year_enrollment (leaid, school_year);
ALTER TABLE gold.school_year_measures ADD CONSTRAINT fk_school_year_measures_school
  FOREIGN KEY (ncessch, school_year) REFERENCES gold.school_year_profile (ncessch, school_year);
