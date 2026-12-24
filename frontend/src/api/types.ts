export type Language = "es" | "en";

export type GrindSize =
  | "extra_coarse"
  | "coarse"
  | "medium_coarse"
  | "medium"
  | "medium_fine"
  | "fine"
  | "extra_fine";

export type MilkType = "whole" | "oat" | "almond" | "soy" | "lactose_free";

export type DrinkPreparationCategory = "milk" | "specialty";

export type KnowledgeTier = "beginner" | "intermediate" | "advanced";

export type QuestionInputType = "single_select" | "multi_select" | "open";

export type UploadBucket = "coffee-bags" | "brew-logs";

export type UploadContentType = "image/jpeg" | "image/png" | "image/webp";

export function resolveKnowledgeTier(level: number): KnowledgeTier {
  if (level <= 1) return "beginner";
  if (level <= 3) return "intermediate";
  return "advanced";
}

export interface GroupOut {
  id: string;
  name: string;
  slug: string;
}

export interface UserSummaryOut {
  id: string;
  display_name: string;
  avatar_url: string | null;
}

export interface UserProfileOut {
  id: string;
  firebase_uid: string;
  email: string;
  display_name: string;
  avatar_url: string | null;
  preferred_language: Language;
  knowledge_level: number;
  default_group: GroupOut;
  created_at: string;
  updated_at: string;
}

export interface UserProfileUpdateIn {
  display_name?: string;
  avatar_url?: string | null;
  preferred_language?: Language;
  knowledge_level?: number;
}

export interface LanguageOptionOut {
  code: Language;
  label: string;
}

export interface ChoiceOptionOut {
  value: string;
  label: string;
}

export interface DrinkPreparationOptionOut {
  label: string;
  category: DrinkPreparationCategory;
}

export interface KnowledgeLevelOptionOut {
  level: number;
  tier: KnowledgeTier;
  label: string;
}

export interface ApiMetaOut {
  language: Language;
  default_language: Language;
  supported_languages: LanguageOptionOut[];
  grind_sizes: ChoiceOptionOut[];
  milk_types: ChoiceOptionOut[];
  drink_preparations: DrinkPreparationOptionOut[];
  knowledge_levels: KnowledgeLevelOptionOut[];
}

export interface SignedUploadIn {
  bucket: UploadBucket;
  filename: string;
  content_type: UploadContentType;
}

export interface SignedUploadOut {
  signed_url: string;
  token: string;
  object_path: string;
  path: string;
}

export interface CoffeeIn {
  origin: string;
  roaster: string;
  varietal_or_process: string;
  roast_date: string;
  bag_image_path?: string | null;
  is_active?: boolean;
}

export interface CoffeePatchIn {
  origin?: string;
  roaster?: string;
  varietal_or_process?: string;
  roast_date?: string;
  bag_image_path?: string | null;
  is_active?: boolean;
}

export interface CoffeeOut {
  id: string;
  group_id: string;
  origin: string;
  roaster: string;
  varietal_or_process: string;
  roast_date: string;
  bag_image_path: string | null;
  is_active: boolean;
  created_by: UserSummaryOut;
  created_at: string;
  updated_at: string;
}

export interface BrewRoundIn {
  coffee_id: string;
  brew_date: string;
  method_name: string;
  with_milk_or_other?: boolean;
  drink_preparation?: string | null;
  milk_type?: MilkType | null;
  grind_size: GrindSize;
  dose_grams: number;
  yield_grams: number;
  brew_image_path?: string | null;
}

export interface BrewRoundPatchIn {
  coffee_id?: string;
  brew_date?: string;
  method_name?: string;
  with_milk_or_other?: boolean;
  drink_preparation?: string | null;
  milk_type?: MilkType | null;
  grind_size?: GrindSize;
  dose_grams?: number;
  yield_grams?: number;
  brew_image_path?: string | null;
}

export interface BrewRoundOut {
  id: string;
  group_id: string;
  coffee_id: string;
  brew_date: string;
  method_name: string;
  with_milk_or_other: boolean;
  drink_preparation: string | null;
  milk_type: MilkType | null;
  grind_size: GrindSize;
  dose_grams: number;
  yield_grams: number;
  dose_yield_ratio: string;
  brew_image_path: string | null;
  logged_by: UserSummaryOut;
  total_cups: number;
  tasting_count: number;
  average_rating: number | null;
  created_at: string;
  updated_at: string;
}

export interface CupTastingUpsertIn {
  cup_count: number;
  rating: number;
  flavor_notes: string[];
  comments: string;
}

export interface CupTastingOut {
  id: string;
  group_id: string;
  brew_round_id: string;
  taster: UserSummaryOut;
  cup_count: number;
  rating: number;
  flavor_notes: string[];
  comments: string;
  created_at: string;
  updated_at: string;
}

export interface BrewRoundDetailOut extends BrewRoundOut {
  tastings: CupTastingOut[];
}

export interface TastingQuestionOut {
  id: string;
  prompt: string;
  input_type: QuestionInputType;
  options: string[];
  placeholder: string | null;
}

export interface TastingAgentQuestionsOut {
  brew_round_id: string;
  knowledge_level: number;
  knowledge_tier: KnowledgeTier;
  language: Language;
  cup_count_default: number;
  questions: TastingQuestionOut[];
}

export interface TastingQuestionAnswerIn {
  question_id: string;
  prompt: string;
  input_type: QuestionInputType;
  selected_options: string[];
  open_answer: string;
}

export interface TastingAgentSubmitIn {
  cup_count: number;
  rating?: number | null;
  answers: TastingQuestionAnswerIn[];
}

export interface CoffeeFiltersAppliedOut {
  search: string | null;
  method_name: string | null;
  grind_size: GrindSize | null;
  from_date: string | null;
  to_date: string | null;
}

export interface CoffeeDateRangeOut {
  min_date: string | null;
  max_date: string | null;
}

export interface CoffeeFiltersOut {
  applied: CoffeeFiltersAppliedOut;
  available_methods: string[];
  available_grind_sizes: GrindSize[];
  date_range: CoffeeDateRangeOut;
}

export interface CoffeeDetailOut extends CoffeeOut {
  brew_count: number;
  can_delete: boolean;
  filters: CoffeeFiltersOut;
  participated_brews: BrewRoundOut[];
}

export interface CoffeeDetailFilterParams {
  search?: string;
  method_name?: string;
  grind_size?: GrindSize | "";
  from_date?: string;
  to_date?: string;
}

export interface UserCupSummaryOut {
  user: UserSummaryOut;
  total_cups: number;
  tasting_count: number;
}

export interface MethodSummaryOut {
  method_name: string;
  brew_count: number;
  total_cups: number;
}

export interface TopRatedCoffeeOut {
  coffee_id: string;
  origin: string;
  roaster: string;
  varietal_or_process: string;
  roast_date: string;
  bag_image_path: string | null;
  is_active: boolean;
  brew_count: number;
  tasting_count: number;
  total_cups: number;
  average_rating: number;
}

export interface GroupSummaryOut {
  group_id: string;
  from_date: string | null;
  to_date: string | null;
  total_brews: number;
  total_cups: number;
  total_tastings: number;
  cups_per_user: UserCupSummaryOut[];
  favorite_methods: MethodSummaryOut[];
  top_rated_coffees: TopRatedCoffeeOut[];
}
