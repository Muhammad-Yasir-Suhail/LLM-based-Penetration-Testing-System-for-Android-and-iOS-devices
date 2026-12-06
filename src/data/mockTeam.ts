import { TeamMember } from "@/types";

// The VulnScope FYP team. Avatars use neutral generated initials (no stock personas).
const avatar = (seed: string) =>
  `https://api.dicebear.com/7.x/initials/svg?seed=${encodeURIComponent(seed)}`;

export const initialTeamMembers: TeamMember[] = [
  {
    id: "user-1",
    name: "Muhammad Abubakar Ali",
    email: "22i-2693@nu.edu.pk",
    role: "Owner",
    status: "Active",
    lastActive: "Just now",
    projectsAssigned: ["Live APK Assessments"],
    avatar: avatar("Muhammad Abubakar Ali")
  },
  {
    id: "user-2",
    name: "Yasir Suhail",
    email: "23i-0566@nu.edu.pk",
    role: "Admin",
    status: "Active",
    lastActive: "Just now",
    projectsAssigned: ["Live APK Assessments"],
    avatar: avatar("Yasir Suhail")
  },
  {
    id: "user-3",
    name: "Amna Malik",
    email: "22i-2715@nu.edu.pk",
    role: "Security Analyst",
    status: "Active",
    lastActive: "Just now",
    projectsAssigned: ["Live APK Assessments"],
    avatar: avatar("Amna Malik")
  }
];
