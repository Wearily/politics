# 4. Axis list and question bank (draft 1)

Generated from `data/axes.yaml` and `data/questions.yaml` by
`tools/check_bank.py`. Edit those files, not this one.

13 topics, 51 axes, 64 questions.

How to read it: each axis runs from side A (-1) to side B (+1). Which
side is A is arbitrary. The five lines under an axis are what a person at
each point supports; they are what the model scores against and what the
site shows as a position label. Each question is a pair of statements and
the person says which is closer to their view.

## Economy and taxes

**First question, asked of everyone**

- Government should do more to regulate business and narrow the gap between rich and poor.
- Government should tax and regulate less and let the economy grow.

### Taxes on high earners and corporations

A: Raise them to pay for public priorities  
B: Cut them to encourage growth

| Value | Position |
|---|---|
| -1 | Supports large tax increases on high earners and corporations |
| -0.5 | Supports modest tax increases on high earners or corporations |
| 0 | Supports keeping current rates |
| +0.5 | Supports modest tax cuts for high earners or corporations |
| +1 | Supports large tax cuts for high earners and corporations |

Question:

- (A) High earners and large companies should pay more in taxes.
- (B) Lower taxes on high earners and companies lead to more jobs and investment.

### Federal spending level

A: Cut spending to shrink government and the deficit  
B: Spend more on public programs

| Value | Position |
|---|---|
| -1 | Supports deep cuts across most federal programs |
| -0.5 | Supports targeted cuts to federal spending |
| 0 | Supports holding spending roughly level |
| +0.5 | Supports moderate increases for domestic programs |
| +1 | Supports major new federal spending programs |

Question:

- (A) The federal government spends too much and should cut back, even on popular programs.
- (B) The federal government should spend more on things like health, schools and roads.

### Regulation of business

A: Stronger rules to protect workers and consumers  
B: Fewer rules so businesses can grow

| Value | Position |
|---|---|
| -1 | Supports much stronger rules on business across industries |
| -0.5 | Supports tighter rules in specific industries |
| 0 | Supports keeping current rules |
| +0.5 | Supports trimming rules in specific industries |
| +1 | Supports broad rollback of federal business rules |

Question:

- (A) Businesses need stronger rules to protect workers, customers and the environment.
- (B) Businesses face too many rules, which raises prices and costs jobs.

### Trade and tariffs

A: Open trade with low tariffs  
B: Tariffs to protect American industry

| Value | Position |
|---|---|
| -1 | Supports removing tariffs and signing new trade agreements |
| -0.5 | Supports lowering tariffs, with narrow exceptions |
| 0 | Supports tariffs only on specific goods or countries |
| +0.5 | Supports broad tariffs on major trading partners |
| +1 | Supports high tariffs on most imports |

Question:

- (A) Free trade lowers prices and should be expanded.
- (B) Tariffs on imports are worth higher prices to protect American jobs.

### Wages and unions

A: Let states and markets set wages; limit union power  
B: A higher federal minimum wage and stronger union rights

| Value | Position |
|---|---|
| -1 | Supports ending the federal minimum wage or national right-to-work |
| -0.5 | Supports leaving wages to states and opposes new union rights |
| 0 | Supports a small minimum wage increase and current union law |
| +0.5 | Supports a substantial minimum wage increase or easier union organizing |
| +1 | Supports a much higher minimum wage and sweeping new union rights |

Question:

- (A) Wages should be set by employers, workers and states, not by Washington.
- (B) Washington should raise the minimum wage and make it easier to join a union.

## Healthcare

**First question, asked of everyone**

- Government should make sure everyone has health coverage, even if taxes rise.
- People should choose and pay for their own coverage, with less government involvement.

### Government role in health coverage

A: Private insurance and market competition  
B: A government plan that covers everyone

| Value | Position |
|---|---|
| -1 | Supports repealing the Affordable Care Act and shrinking government's role |
| -0.5 | Supports scaling back Affordable Care Act rules or subsidies |
| 0 | Supports keeping the current mix of private and public coverage |
| +0.5 | Supports a public option or larger insurance subsidies |
| +1 | Supports a single government plan covering everyone |

Question:

- (A) Competing private insurers serve patients better than a government plan would.
- (B) One government plan for everyone would serve patients better than private insurers.

### Prescription drug prices

A: Government negotiates or caps drug prices  
B: Market pricing to protect new drug development

| Value | Position |
|---|---|
| -1 | Supports government-set price caps on most drugs |
| -0.5 | Supports expanding Medicare negotiation to more drugs |
| 0 | Supports keeping current negotiation as is |
| +0.5 | Supports narrowing government negotiation |
| +1 | Supports ending government drug price negotiation |

Question:

- (A) Government should limit what drug companies can charge.
- (B) Limiting drug prices would mean fewer new medicines.

### Medicaid and low-income coverage

A: Tighter eligibility and work requirements  
B: Broader eligibility and more funding

| Value | Position |
|---|---|
| -1 | Supports large Medicaid cuts or converting it to capped grants |
| -0.5 | Supports work requirements or tighter eligibility checks |
| 0 | Supports keeping Medicaid as it is |
| +0.5 | Supports expanding Medicaid in states that have not |
| +1 | Supports broad expansion of eligibility and benefits nationwide |

Question:

- (A) Adults who can work should have to work or train to keep Medicaid.
- (B) Medicaid should cover more low-income people, without work conditions.

## Immigration

**First question, asked of everyone**

- Immigration strengthens the country overall and should be made easier.
- Immigration is too high and the laws should be enforced more strictly.

### Enforcement inside the country

A: Focus on people who commit serious crimes  
B: Remove everyone who is here illegally

| Value | Position |
|---|---|
| -1 | Supports sharply limiting immigration arrests and deportations |
| -0.5 | Supports deporting mainly people convicted of serious crimes |
| 0 | Supports current enforcement levels |
| +0.5 | Supports expanding deportations beyond people with criminal records |
| +1 | Supports deporting all people in the country illegally |

Question:

- (A) Deportation should focus on people who have committed serious crimes.
- (B) Anyone in the country illegally should be subject to deportation.

### Legal immigration levels

A: Admit fewer legal immigrants  
B: Admit more legal immigrants

| Value | Position |
|---|---|
| -1 | Supports large cuts to legal immigration |
| -0.5 | Supports modest cuts or ending some visa categories |
| 0 | Supports keeping current levels |
| +0.5 | Supports more visas for workers or families |
| +1 | Supports large increases in legal immigration |

Question:

- (A) The country should admit fewer legal immigrants each year.
- (B) The country should admit more legal immigrants each year.

### People living here without legal status

A: A path to citizenship  
B: No legal status

| Value | Position |
|---|---|
| -1 | Supports a path to citizenship for most people here illegally |
| -0.5 | Supports citizenship for those brought as children and long-term residents |
| 0 | Supports legal status without citizenship for some groups |
| +0.5 | Opposes legal status, with narrow exceptions |
| +1 | Opposes any legal status for people here illegally |

Question:

- (A) People who have lived here illegally for years should be able to earn citizenship.
- (B) People who came illegally should not be given legal status.

### Asylum and the border

A: Restrict asylum claims at the border  
B: Keep asylum widely available

| Value | Position |
|---|---|
| -1 | Supports closing the border to most asylum claims |
| -0.5 | Supports stricter asylum standards and faster removals |
| 0 | Supports current asylum rules with more border staffing |
| +0.5 | Supports more capacity to hear claims and fewer restrictions |
| +1 | Supports broadly open access to asylum |

Question:

- (A) Most people who cross the border to claim asylum should be turned back quickly.
- (B) People who reach the border should get a full hearing on their asylum claim.

## Abortion and reproductive health

**First question, asked of everyone**

- Abortion should be illegal in most or all cases.
- Abortion should be legal in most or all cases.

### When abortion should be legal

A: Illegal in nearly all cases  
B: A decision for the patient and doctor throughout pregnancy

| Value | Position |
|---|---|
| -1 | Supports banning abortion in nearly all cases |
| -0.5 | Supports a ban early in pregnancy, with exceptions |
| 0 | Supports legal abortion in roughly the first trimester, with later exceptions |
| +0.5 | Supports legal abortion until viability |
| +1 | Supports few or no legal limits on abortion |

Question:

- (A) Abortion should be banned early in pregnancy, with limited exceptions.
- (B) Abortion should stay legal at least until a fetus could survive outside the womb.

### Who sets abortion law

A: One national law  
B: Each state decides

| Value | Position |
|---|---|
| -1 | Supports a federal law that overrides all state abortion laws |
| -0.5 | Supports a federal minimum standard that states can build on |
| 0 | Has not committed to federal or state control |
| +0.5 | Prefers state control but is open to limited federal rules |
| +1 | Opposes any federal abortion law |

Question:

- (A) Abortion law should be the same in every state.
- (B) Each state should set its own abortion law.

### Abortion pills, IVF and contraception

A: Guarantee access in federal law  
B: Allow limits on access

| Value | Position |
|---|---|
| -1 | Supports federal guarantees for abortion pills, IVF and contraception |
| -0.5 | Supports federal guarantees for IVF and contraception only |
| 0 | Supports current access without new federal law |
| +0.5 | Supports new limits on abortion pills |
| +1 | Supports limits on abortion pills and on some IVF or contraception methods |

Question:

- (A) Federal law should guarantee access to abortion pills, IVF and birth control.
- (B) States should be able to limit abortion pills and regulate fertility treatment.

## Guns

**First question, asked of everyone**

- Reducing gun violence requires stricter gun laws.
- Protecting the right to own guns matters more than adding restrictions.

### Buying a gun

A: Background checks on every sale, with waiting periods  
B: Few federal conditions on buying

| Value | Position |
|---|---|
| -1 | Supports licensing, waiting periods and checks on all sales |
| -0.5 | Supports background checks on all sales |
| 0 | Supports current checks at licensed dealers |
| +0.5 | Opposes new purchase rules |
| +1 | Supports repealing existing federal purchase rules |

Question:

- (A) Every gun sale, including private ones, should require a background check.
- (B) Law-abiding adults should be able to buy guns without more federal steps.

### Types of weapons

A: No bans on commonly owned firearms  
B: Ban assault-style weapons and large magazines

| Value | Position |
|---|---|
| -1 | Supports repealing existing limits on firearm types |
| -0.5 | Opposes any new bans on firearm types |
| 0 | Supports limits on accessories only, such as bump stocks |
| +0.5 | Supports banning new sales of assault-style weapons |
| +1 | Supports banning and buying back assault-style weapons |

Question:

- (A) Adults should be free to own semi-automatic rifles such as the AR-15.
- (B) Sales of semi-automatic rifles such as the AR-15 should be banned.

### Carrying guns in public

A: Strict permits and local limits  
B: Carry without a permit, nationwide

| Value | Position |
|---|---|
| -1 | Supports strict permit standards and broad gun-free zones |
| -0.5 | Supports permits with training requirements |
| 0 | Supports leaving carry rules to each state |
| +0.5 | Supports requiring states to honor other states' permits |
| +1 | Supports nationwide carry without a permit |

Question:

- (A) Carrying a gun in public should require a permit and training.
- (B) Adults who can legally own a gun should be able to carry it without a permit.

### Removing guns from people judged dangerous

A: Courts can order temporary removal  
B: Removal without a conviction violates rights

| Value | Position |
|---|---|
| -1 | Supports a national red-flag law |
| -0.5 | Supports federal funding for state red-flag laws |
| 0 | Supports leaving red-flag laws entirely to states |
| +0.5 | Opposes federal support for red-flag laws |
| +1 | Supports blocking or repealing red-flag laws |

Question:

- (A) A judge should be able to temporarily take guns from someone shown to be dangerous.
- (B) Nobody should lose their guns without being convicted of a crime.

## Climate and energy

**First question, asked of everyone**

- Affordable, reliable energy should come first, including more oil and gas.
- Cutting emissions should come first, even if energy costs more for a while.

### Oil, gas and coal

A: Expand production  
B: Phase production down

| Value | Position |
|---|---|
| -1 | Supports opening far more land and water to drilling and mining |
| -0.5 | Supports faster permits and more production |
| 0 | Supports keeping production at current levels |
| +0.5 | Supports ending new leases on public land |
| +1 | Supports a set timeline to phase out fossil fuels |

Question:

- (A) The country should produce more oil and gas.
- (B) The country should wind down oil and gas production over time.

### Public money for clean energy

A: Large public investment  
B: No subsidies; let the market choose

| Value | Position |
|---|---|
| -1 | Supports large new public investment in clean energy |
| -0.5 | Supports keeping or extending current clean energy credits |
| 0 | Supports credits for some technologies only |
| +0.5 | Supports phasing out clean energy credits |
| +1 | Supports ending all clean energy subsidies now |

Question:

- (A) Government should invest heavily in wind, solar and electric vehicles.
- (B) Government should not subsidize any kind of energy.

### Limits on emissions

A: Loosen limits on vehicles and power plants  
B: Binding limits and targets

| Value | Position |
|---|---|
| -1 | Supports removing federal authority to limit greenhouse gases |
| -0.5 | Supports rolling back current emission rules |
| 0 | Supports keeping current emission rules |
| +0.5 | Supports tighter rules on vehicles or power plants |
| +1 | Supports binding national targets or a price on carbon |

Question:

- (A) Pollution limits on cars and power plants cost too much and should be eased.
- (B) Pollution limits on cars and power plants should be tightened.

## Education

**First question, asked of everyone**

- Public money should go toward strengthening public schools.
- Families should be able to use public money at the school they choose.

### Public money and school choice

A: Keep public money in public schools  
B: Let funding follow students to any school

| Value | Position |
|---|---|
| -1 | Opposes public funding for private or charter schools |
| -0.5 | Opposes vouchers but accepts public charter schools |
| 0 | Supports limited choice programs for low-income students |
| +0.5 | Supports broad voucher or tax-credit programs |
| +1 | Supports funding that follows every student to any school |

Question:

- (A) Vouchers for private school take money that public schools need.
- (B) Vouchers for private school give families a way out of schools that fail them.

### Federal role in schools

A: Leave schools to states  
B: A strong federal role in funding and standards

| Value | Position |
|---|---|
| -1 | Supports closing the federal Department of Education |
| -0.5 | Supports shrinking the federal role and sending funds to states as grants |
| 0 | Supports the current federal role |
| +0.5 | Supports more federal funding for schools |
| +1 | Supports much more federal funding with national standards |

Question:

- (A) Schools should be run by states and towns, with little federal involvement.
- (B) The federal government should fund schools more and hold them to shared standards.

### College costs and student debt

A: Forgive debt and make public college free  
B: Borrowers repay; no forgiveness

| Value | Position |
|---|---|
| -1 | Supports broad debt cancellation and tuition-free public college |
| -0.5 | Supports targeted forgiveness and larger grants |
| 0 | Supports income-based repayment as it exists |
| +0.5 | Opposes forgiveness and supports limits on federal lending |
| +1 | Supports ending federal forgiveness programs and reducing federal loans |

Question:

- (A) Government should cancel student debt and make public college tuition-free.
- (B) People who borrowed for college should repay it, without taxpayer help.

### Who shapes what is taught

A: Lawmakers and parents can restrict topics and books  
B: Educators decide

| Value | Position |
|---|---|
| -1 | Supports laws restricting teaching on race and gender, and parent removal of books |
| -0.5 | Supports parent review and opt-outs |
| 0 | Supports local school board control |
| +0.5 | Opposes state laws restricting topics or books |
| +1 | Supports federal protection against curriculum and book restrictions |

Question:

- (A) Parents and lawmakers should be able to keep certain topics and books out of schools.
- (B) Teachers and librarians should decide what is taught and what is on the shelves.

## Foreign policy and defense

**First question, asked of everyone**

- The country is safer when it leads abroad and stands by its allies.
- The country should pull back from foreign commitments and focus on problems at home.

### Military spending

A: Spend less  
B: Spend more

| Value | Position |
|---|---|
| -1 | Supports large cuts to the military budget |
| -0.5 | Supports modest cuts to the military budget |
| 0 | Supports keeping the military budget level |
| +0.5 | Supports modest increases to the military budget |
| +1 | Supports large increases to the military budget |

Question:

- (A) The military budget is too large and should be reduced.
- (B) The military budget should grow to meet rising threats.

### America's role abroad

A: Lead alliances and stay engaged  
B: Reduce commitments and focus at home

| Value | Position |
|---|---|
| -1 | Supports expanding alliances and commitments abroad |
| -0.5 | Supports keeping current alliances such as NATO |
| 0 | Supports alliances if allies pay more |
| +0.5 | Supports reducing troops and commitments abroad |
| +1 | Supports leaving major alliances |

Question:

- (A) Alliances like NATO are worth what they cost.
- (B) Allies rely on America too much, and commitments like NATO should be reduced.

### Ukraine

A: Keep sending military aid  
B: End aid and press for a settlement

| Value | Position |
|---|---|
| -1 | Supports more military aid until Russia withdraws |
| -0.5 | Supports continuing aid at current levels |
| 0 | Supports aid tied to conditions or negotiations |
| +0.5 | Supports reducing aid and pressing for a settlement |
| +1 | Supports ending aid to Ukraine |

Question:

- (A) America should keep arming Ukraine against Russia.
- (B) America should stop arming Ukraine and push both sides to settle.

### Israel and the Palestinians

A: Condition or end military aid to Israel  
B: Military aid to Israel without conditions

| Value | Position |
|---|---|
| -1 | Supports ending military aid to Israel |
| -0.5 | Supports conditions on military aid to Israel |
| 0 | Supports aid alongside pressure for a two-state outcome |
| +0.5 | Supports aid without conditions |
| +1 | Supports increased aid and opposes pressure on Israeli policy |

Question:

- (A) Military aid to Israel should depend on how Israel treats Palestinians.
- (B) Military aid to Israel should continue without conditions.

### China

A: Keep trade ties and cooperate where possible  
B: Confront and separate the economies

| Value | Position |
|---|---|
| -1 | Supports closer economic ties and cooperation with China |
| -0.5 | Supports keeping trade with limits on sensitive technology |
| 0 | Supports targeted tariffs and export controls |
| +0.5 | Supports broad tariffs and investment limits |
| +1 | Supports separating the two economies as far as possible |

Question:

- (A) Trade with China benefits Americans and should mostly continue.
- (B) America should cut economic ties with China, even if prices rise.

## Crime and justice

**First question, asked of everyone**

- The best way to reduce crime is more police and tougher penalties.
- The best way to reduce crime is prevention, treatment and a fairer system.

### Policing

A: More funding and authority for police  
B: More accountability; shift some funds to alternatives

| Value | Position |
|---|---|
| -1 | Supports much more police funding and fewer limits on police |
| -0.5 | Supports more police funding |
| 0 | Supports current funding with some new oversight |
| +0.5 | Supports stronger accountability rules, such as limits on legal immunity |
| +1 | Supports moving funds from police to other services |

Question:

- (A) Police need more officers, funding and freedom to do their jobs.
- (B) Police need more oversight, and some of their work should go to other services.

### Prison sentences

A: Shorter sentences and alternatives to prison  
B: Longer sentences

| Value | Position |
|---|---|
| -1 | Supports ending mandatory minimums and broad sentence reductions |
| -0.5 | Supports shorter sentences for nonviolent offenses |
| 0 | Supports current sentencing law |
| +0.5 | Supports longer sentences for violent or repeat offenses |
| +1 | Supports new mandatory minimums and longer sentences broadly |

Question:

- (A) Too many people are in prison for too long.
- (B) Sentences are too light and should be longer.

### Marijuana and drug laws

A: Keep drugs federally illegal  
B: Legalize marijuana; treat drug use as a health matter

| Value | Position |
|---|---|
| -1 | Supports stricter enforcement of all federal drug laws |
| -0.5 | Opposes federal marijuana legalization |
| 0 | Supports leaving marijuana to states or easing its federal classification |
| +0.5 | Supports federal marijuana legalization |
| +1 | Supports legal marijuana and removing criminal penalties for drug possession |

Question:

- (A) Marijuana should stay illegal under federal law.
- (B) Marijuana should be legal nationwide.

### Death penalty

A: Abolish it  
B: Keep and extend it

| Value | Position |
|---|---|
| -1 | Supports abolishing the death penalty |
| -0.5 | Supports a pause on federal executions |
| 0 | Supports keeping it for the most serious crimes |
| +0.5 | Supports resuming and speeding up federal executions |
| +1 | Supports extending it to more crimes |

Question:

- (A) The death penalty should be abolished.
- (B) The death penalty should be kept for the worst crimes.

## Civil rights and identity

**First question, asked of everyone**

- Laws should do more to protect LGBTQ people and racial minorities from unequal treatment.
- Laws should treat everyone the same and protect freedom of belief.

### Transgender policy

A: Protections based on gender identity  
B: Rules based on sex at birth

| Value | Position |
|---|---|
| -1 | Supports federal protection for gender identity in sports, facilities and medical care |
| -0.5 | Supports protections with case-by-case rules for sports |
| 0 | Supports leaving these questions to states or local bodies |
| +0.5 | Supports sex-at-birth rules for school sports |
| +1 | Supports sex-at-birth rules for sports and facilities, and limits on youth medical transition |

Question:

- (A) Transgender people should be treated according to their gender identity in sports and facilities.
- (B) Sports teams and facilities should be separated by sex at birth.

### LGBTQ protections and religious objections

A: Protect the right of religious objectors to opt out  
B: One anti-discrimination law covering everyone

| Value | Position |
|---|---|
| -1 | Supports broad religious exemptions from anti-discrimination law |
| -0.5 | Supports exemptions for religious organizations and small businesses |
| 0 | Supports current law |
| +0.5 | Supports a federal LGBTQ anti-discrimination law with narrow exemptions |
| +1 | Supports a federal LGBTQ anti-discrimination law without religious exemptions |

Question:

- (A) Business owners should be able to decline work that conflicts with their religious beliefs.
- (B) Businesses open to the public should have to serve LGBTQ customers the same as anyone.

### Race-conscious programs and diversity policy

A: End them; treat everyone the same regardless of race  
B: Use them to address unequal outcomes

| Value | Position |
|---|---|
| -1 | Supports banning race-conscious and diversity programs in government and funded institutions |
| -0.5 | Supports ending them in federal agencies |
| 0 | Supports programs based on income, not race |
| +0.5 | Supports keeping current diversity programs |
| +1 | Supports expanding race-conscious programs |

Question:

- (A) Hiring and admissions should never take race into account.
- (B) Hiring and admissions may consider race to make up for unequal opportunity.

## Democracy and government

**First question, asked of everyone**

- The bigger problem in elections is that eligible people find it hard to vote.
- The bigger problem in elections is weak safeguards against ineligible voting.

### Voting rules

A: Make voting easier with more mail and early voting  
B: Stricter ID and proof of citizenship

| Value | Position |
|---|---|
| -1 | Supports automatic registration and national mail and early voting standards |
| -0.5 | Supports expanding early or mail voting |
| 0 | Supports leaving rules to states |
| +0.5 | Supports photo ID requirements |
| +1 | Supports proof of citizenship to register and tight limits on mail voting |

Question:

- (A) Every voter should be able to vote by mail or early without giving a reason.
- (B) Voters should show photo ID, and mail voting should be limited.

### Money in politics

A: Political spending is protected speech  
B: Strict limits and full disclosure

| Value | Position |
|---|---|
| -1 | Supports removing limits on political contributions |
| -0.5 | Opposes new limits or disclosure rules |
| 0 | Supports current law |
| +0.5 | Supports required disclosure of large donors |
| +1 | Supports a constitutional amendment to limit political spending |

Question:

- (A) Spending money to support a candidate is free speech and should not be capped.
- (B) Political spending should be capped and every large donor made public.

### Presidential power

A: The president should control the executive branch fully  
B: Congress and courts should check the president closely

| Value | Position |
|---|---|
| -1 | Supports presidential power to dismiss officials and redirect spending at will |
| -0.5 | Supports more presidential control over agencies |
| 0 | Supports the current balance |
| +0.5 | Supports new limits on emergency powers or dismissals |
| +1 | Supports strong new limits on presidential power and independent agencies |

Question:

- (A) A president needs full control over federal agencies to carry out what voters chose.
- (B) Congress and the courts should keep tight limits on what any president can do.

### The Senate filibuster

A: End it  
B: Keep the 60-vote rule

| Value | Position |
|---|---|
| -1 | Supports ending the filibuster |
| -0.5 | Supports exceptions for certain bills |
| 0 | Supports requiring senators to hold the floor to block a bill |
| +0.5 | Supports keeping it as is |
| +1 | Supports writing the 60-vote rule into law |

Question:

- (A) A simple majority should be enough to pass bills in the Senate.
- (B) Most bills should still need 60 Senate votes, so both parties have a say.

### The Supreme Court

A: Leave the Court as it is  
B: Term limits, a binding ethics code, or more seats

| Value | Position |
|---|---|
| -1 | Opposes any change to the Court |
| -0.5 | Opposes structural change but accepts a voluntary ethics code |
| 0 | Supports a binding ethics code only |
| +0.5 | Supports term limits for justices |
| +1 | Supports adding seats to the Court |

Question:

- (A) The Supreme Court should be left as it is.
- (B) Supreme Court justices should have term limits.

## Technology and privacy

**First question, asked of everyone**

- Government should set firm rules for tech companies and AI.
- Government rules would slow innovation, and companies should mostly govern themselves.

### Rules for artificial intelligence

A: Binding federal safety rules  
B: A light touch to keep America ahead

| Value | Position |
|---|---|
| -1 | Supports licensing or pre-release testing of advanced AI |
| -0.5 | Supports binding safety and transparency rules |
| 0 | Supports voluntary standards |
| +0.5 | Opposes new federal AI rules |
| +1 | Supports blocking states from regulating AI |

Question:

- (A) Powerful AI systems should pass safety checks required by law before release.
- (B) New AI laws would let other countries take the lead.

### Power of large tech companies

A: Leave it to competition  
B: Break up or restrict the largest companies

| Value | Position |
|---|---|
| -1 | Opposes antitrust action against tech companies |
| -0.5 | Supports enforcing current law case by case |
| 0 | Supports closer review of mergers |
| +0.5 | Supports new laws limiting how platforms favor their own products |
| +1 | Supports breaking up the largest tech companies |

Question:

- (A) Big tech companies earned their size by making products people want.
- (B) Big tech companies have too much power and some should be broken up.

### Surveillance and personal data

A: Broad surveillance powers for security  
B: Warrants and strict limits on data collection

| Value | Position |
|---|---|
| -1 | Supports expanding surveillance powers |
| -0.5 | Supports renewing current surveillance powers unchanged |
| 0 | Supports renewal with added oversight |
| +0.5 | Supports requiring warrants to search Americans' data |
| +1 | Supports ending bulk collection and a strict national privacy law |

Question:

- (A) Security agencies need broad access to communications data to stop threats.
- (B) Agencies should need a warrant before looking at any American's data.

### Content on social media

A: Platforms should remove more harmful or false content  
B: Platforms should not restrict lawful speech

| Value | Position |
|---|---|
| -1 | Supports making platforms legally liable for harmful content |
| -0.5 | Supports required moderation standards for the largest platforms |
| 0 | Supports leaving moderation to platforms |
| +0.5 | Supports limits on platforms removing lawful speech |
| +1 | Supports treating platforms as carriers that must host all lawful speech |

Question:

- (A) Social media companies should be required to take down harmful and false content.
- (B) Social media companies should not remove posts that are legal.

## Safety net and families

**First question, asked of everyone**

- Government should do more to help people afford housing, food and childcare.
- Aid programs are large enough, and the focus should be on work and self-reliance.

### Social Security and Medicare

A: Raise taxes to keep or expand benefits  
B: Slow cost growth by changing benefits

| Value | Position |
|---|---|
| -1 | Supports higher payroll taxes on high earners to expand benefits |
| -0.5 | Supports higher taxes to keep current benefits |
| 0 | Supports no changes to taxes or benefits |
| +0.5 | Supports raising the retirement age or slowing benefit growth for future retirees |
| +1 | Supports private accounts or major restructuring |

Question:

- (A) Keep Social Security benefits as promised by raising taxes on high earners.
- (B) Keep Social Security solvent by raising the retirement age for younger workers.

### Conditions on food and cash aid

A: Aid without work requirements  
B: Work requirements for aid

| Value | Position |
|---|---|
| -1 | Supports removing work requirements and increasing benefits |
| -0.5 | Supports easing current work requirements |
| 0 | Supports current rules |
| +0.5 | Supports adding work requirements to more programs |
| +1 | Supports strict work requirements and time limits across aid programs |

Question:

- (A) Food and cash aid should go to people in need, whether or not they work.
- (B) Adults who can work should have to work or train to receive aid.

### Housing costs

A: Cut rules so more homes get built privately  
B: Federal money for affordable housing and rent help

| Value | Position |
|---|---|
| -1 | Supports cutting federal housing programs and relying on private building |
| -0.5 | Supports incentives for looser local building rules, with no new spending |
| 0 | Supports both looser rules and current funding |
| +0.5 | Supports more funding for rent help and affordable housing |
| +1 | Supports large public housing investment or national limits on rent increases |

Question:

- (A) Housing gets cheaper when rules are cut and builders can build more.
- (B) Housing gets cheaper when government funds affordable homes and helps with rent.

### Support for families

A: A larger child credit for all families and paid leave  
B: Credits tied to work; no new federal program

| Value | Position |
|---|---|
| -1 | Supports monthly child payments to all families and federal paid leave |
| -0.5 | Supports a larger child tax credit that includes non-earning families |
| 0 | Supports the current child tax credit |
| +0.5 | Supports credits only for working taxpayers and employer incentives for leave |
| +1 | Opposes expanding family credits or creating paid leave |

Question:

- (A) Every family with children should get a monthly payment, working or not.
- (B) Tax breaks for children should go to parents who work.
