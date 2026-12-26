// Centrally configurable product identity and optional academic metadata.
// Leave optional academic fields empty until confirmed; empty fields stay hidden in UI.
export const BRANDING = {
  fullTitle: "Intelligent Traffic Analytics System",
  compactName: "TrafficLens AI",
  adminContactEmail: "kavihoney946@gmail.com",
  tagline:
    "Analyze traffic footage, monitor vehicle movement, identify potential violations and generate actionable insights using computer vision.",
  disclaimer:
    "Detected violations and calculated fines are intended for academic demonstration and require human verification.",
  academic: {
    department: "",
    college: "",
    academicYear: "",
    guideName: "",
    teamMembers: [] as string[],
  },
};
