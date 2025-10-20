export interface Disease {
  id: number;
  name: string;
  description: string;
  category: "Chronic" | "Infectious" | "Mental Health" | "Autoimmune" | "Cancer";
  popular?: boolean;
  plans: {
    duration: "Monthly" | "6-Month" | "Yearly";
    price: number;
    savings?: string;
  }[];
}

export const diseases: Disease[] = [
  {
    id: 1,
    name: "Diabetes Type 2",
    description: "Chronic condition affecting blood sugar regulation",
    category: "Chronic",
    popular: true,
    plans: [
      { duration: "Monthly", price: 15 },
      { duration: "6-Month", price: 75, savings: "Save 17%" },
      { duration: "Yearly", price: 135, savings: "Save 25%" },
    ],
  },
  {
    id: 2,
    name: "Hypertension",
    description: "High blood pressure management and monitoring",
    category: "Chronic",
    popular: true,
    plans: [
      { duration: "Monthly", price: 12 },
      { duration: "6-Month", price: 60, savings: "Save 17%" },
      { duration: "Yearly", price: 108, savings: "Save 25%" },
    ],
  },
  {
    id: 3,
    name: "Malaria",
    description: "Parasitic infection transmitted by mosquitoes",
    category: "Infectious",
    plans: [
      { duration: "Monthly", price: 10 },
      { duration: "6-Month", price: 50, savings: "Save 17%" },
      { duration: "Yearly", price: 90, savings: "Save 25%" },
    ],
  },
  {
    id: 4,
    name: "Asthma",
    description: "Respiratory condition causing breathing difficulties",
    category: "Chronic",
    plans: [
      { duration: "Monthly", price: 14 },
      { duration: "6-Month", price: 70, savings: "Save 17%" },
      { duration: "Yearly", price: 126, savings: "Save 25%" },
    ],
  },
  {
    id: 5,
    name: "Depression",
    description: "Mental health support and coping strategies",
    category: "Mental Health",
    popular: true,
    plans: [
      { duration: "Monthly", price: 18 },
      { duration: "6-Month", price: 90, savings: "Save 17%" },
      { duration: "Yearly", price: 162, savings: "Save 25%" },
    ],
  },
  {
    id: 6,
    name: "Anxiety Disorder",
    description: "Management strategies for anxiety and stress",
    category: "Mental Health",
    plans: [
      { duration: "Monthly", price: 18 },
      { duration: "6-Month", price: 90, savings: "Save 17%" },
      { duration: "Yearly", price: 162, savings: "Save 25%" },
    ],
  },
  {
    id: 7,
    name: "Rheumatoid Arthritis",
    description: "Autoimmune condition affecting joints",
    category: "Autoimmune",
    plans: [
      { duration: "Monthly", price: 16 },
      { duration: "6-Month", price: 80, savings: "Save 17%" },
      { duration: "Yearly", price: 144, savings: "Save 25%" },
    ],
  },
  {
    id: 8,
    name: "Breast Cancer",
    description: "Support and information for breast cancer patients",
    category: "Cancer",
    plans: [
      { duration: "Monthly", price: 20 },
      { duration: "6-Month", price: 100, savings: "Save 17%" },
      { duration: "Yearly", price: 180, savings: "Save 25%" },
    ],
  },
  {
    id: 9,
    name: "Tuberculosis",
    description: "Bacterial infection primarily affecting lungs",
    category: "Infectious",
    plans: [
      { duration: "Monthly", price: 12 },
      { duration: "6-Month", price: 60, savings: "Save 17%" },
      { duration: "Yearly", price: 108, savings: "Save 25%" },
    ],
  },
  {
    id: 10,
    name: "HIV/AIDS",
    description: "Comprehensive care and support management",
    category: "Infectious",
    plans: [
      { duration: "Monthly", price: 22 },
      { duration: "6-Month", price: 110, savings: "Save 17%" },
      { duration: "Yearly", price: 198, savings: "Save 25%" },
    ],
  },
  {
    id: 11,
    name: "Lupus",
    description: "Autoimmune disease affecting multiple organs",
    category: "Autoimmune",
    plans: [
      { duration: "Monthly", price: 17 },
      { duration: "6-Month", price: 85, savings: "Save 17%" },
      { duration: "Yearly", price: 153, savings: "Save 25%" },
    ],
  },
  {
    id: 12,
    name: "Multiple Sclerosis",
    description: "Neurological condition affecting the central nervous system",
    category: "Autoimmune",
    plans: [
      { duration: "Monthly", price: 19 },
      { duration: "6-Month", price: 95, savings: "Save 17%" },
      { duration: "Yearly", price: 171, savings: "Save 25%" },
    ],
  },
];
