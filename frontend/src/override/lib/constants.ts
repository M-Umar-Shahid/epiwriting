export const BASE_URL = "http://127.0.0.1:8001";
console.log("BASE_URL", BASE_URL);
export const SIGNUP_ENDPOINT = `${BASE_URL}/api/v1/auth/signup`;
export const DISEASES_ENDPOINT = `${BASE_URL}/api/v1/diseases`;
export const PLANS_ENDPOINT = `${BASE_URL}/api/v1/plans`;
export const STRIPE_CHECKOUT_ENDPOINT = `${BASE_URL}/api/stripe/checkout`;
export const STRIPE_USER_SUBSCRIPTIONS = `${BASE_URL}/api/stripe/user-subscriptions`;
// export const STRIPE_CANCEL_SUBSCRIPTION = `${BASE_URL}/api/stripe/cancel-subscription`;
