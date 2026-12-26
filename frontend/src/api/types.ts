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

export type GroupRole = "owner" | "admin" | "member";

export type CoffeeRole = "coffee_dealer" | "coffee_brewer" | "coffee_taster";

export const COFFEE_ROLE_ORDER: readonly CoffeeRole[] = [
  "coffee_dealer",
  "coffee_brewer",
  "coffee_taster",
] as const;

export type InviteType = "link" | "email";

export type InviteStatus = "active" | "expired" | "exhausted" | "revoked" | "declined";

export type AssignableInviteGroupRole = "member" | "admin";

export function resolveKnowledgeTier(level: number): KnowledgeTier {
  if (level <= 1) return "beginner";
  if (level <= 3) return "intermediate";
  return "advanced";
}

export interface GroupOut {
  id: string;
  name: string;
  slug: string;
  description: string;
  is_active: boolean;
}

export interface UserSummaryOut {
  id: string;
  display_name: string;
  avatar_url: string | null;
}

export interface MyGroupMembershipOut {
  group_id: string;
  group: GroupOut;
  group_role: GroupRole;
  coffee_roles: CoffeeRole[];
  member_count: number;
  joined_at: string;
}

export interface UserProfileOut {
  id: string;
  firebase_uid: string;
  email: string;
  display_name: string;
  avatar_url: string | null;
  preferred_language: Language;
  knowledge_level: number;
  is_platform_admin: boolean;
  active_group: GroupOut | null;
  active_membership: MyGroupMembershipOut | null;
  memberships: MyGroupMembershipOut[];
  pending_invites_count: number;
  created_at: string;
  updated_at: string;
}

export interface UserProfileUpdateIn {
  display_name?: string;
  avatar_url?: string | null;
  preferred_language?: Language;
  knowledge_level?: number;
  active_group_id?: string;
}

export interface LanguageOptionOut {
  code: Language;
  label: string;
}

export interface ChoiceOptionOut {
  value: string;
  label: string;
}

export interface RoleOptionOut {
  value: string;
  label: string;
  description: string;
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
  group_roles: RoleOptionOut[];
  coffee_roles: RoleOptionOut[];
}

export interface GroupCreateIn {
  name: string;
  slug?: string | null;
  description?: string;
  owner_email?: string | null;
  initial_owner_coffee_roles?: CoffeeRole[];
}

export interface GroupPatchIn {
  name?: string;
  description?: string;
  is_active?: boolean;
}

export interface GroupDetailOut extends GroupOut {
  member_count: number;
  owner_count: number;
  created_by: UserSummaryOut | null;
  my_membership: MyGroupMembershipOut | null;
  created_at: string;
  updated_at: string;
}

export interface GroupMemberOut {
  id: string;
  group_id: string;
  user: UserSummaryOut;
  email: string;
  group_role: GroupRole;
  coffee_roles: CoffeeRole[];
  invited_by: UserSummaryOut | null;
  joined_at: string;
  updated_at: string;
}

export interface GroupMemberPatchIn {
  group_role?: GroupRole;
  coffee_roles?: CoffeeRole[];
}

export interface GroupInviteCreateIn {
  invite_type: InviteType;
  invited_email?: string | null;
  assigned_group_role?: AssignableInviteGroupRole;
  assigned_coffee_roles?: CoffeeRole[];
  max_uses?: number | null;
  expires_in_days?: number | null;
}

export interface GroupInviteOut {
  id: string;
  group_id: string;
  code: string;
  join_path: string;
  invite_type: InviteType;
  invited_email: string | null;
  assigned_group_role: GroupRole;
  assigned_coffee_roles: CoffeeRole[];
  max_uses: number | null;
  use_count: number;
  status: InviteStatus;
  expires_at: string | null;
  revoked_at: string | null;
  declined_at: string | null;
  created_by: UserSummaryOut | null;
  created_at: string;
}

export interface PendingInviteOut {
  id: string;
  code: string;
  join_path: string;
  group: GroupOut;
  assigned_group_role: GroupRole;
  assigned_coffee_roles: CoffeeRole[];
  expires_at: string | null;
  invited_by: UserSummaryOut | null;
  created_at: string;
}

export interface InvitePreviewOut {
  id: string;
  code: string;
  invite_type: InviteType;
  group: GroupOut;
  member_count: number;
  assigned_group_role: GroupRole;
  assigned_coffee_roles: CoffeeRole[];
  status: InviteStatus;
  expires_at: string | null;
  invited_by: UserSummaryOut | null;
  already_member: boolean;
}

export interface PlatformGroupSummaryOut extends GroupOut {
  member_count: number;
  owner_count: number;
  created_by: UserSummaryOut | null;
  created_at: string;
  updated_at: string;
}

export interface AssignGroupOwnerIn {
  email?: string | null;
  user_id?: string | null;
  coffee_roles?: CoffeeRole[];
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
  can_edit: boolean;
  can_delete: boolean;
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
  can_edit: boolean;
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
