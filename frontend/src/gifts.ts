export const giftGroups = {
  sweets: {donut: "🍩", chocolate: "🍫", cupcake: "🧁", cookie: "🍪", candy: "🍬", lollipop: "🍭", cake: "🍰", iceCream: "🍦"},
  drinks: {coffee: "☕", beer: "🍺", wine: "🍷", bubbleTea: "🧋", tea: "🍵", soda: "🥤", juice: "🧃", milk: "🥛"},
  gestures: {
    middleFinger: "🖕", thumbsUp: "👍", thumbsDown: "👎", victoryHand: "✌️", loveYou: "🤟",
    rockOn: "🤘", okHand: "👌", clapping: "👏", heartHands: "🫶", pinchedFingers: "🤌",
    fistBump: "👊", callMe: "🤙", raisedHands: "🙌", foldedHands: "🙏", fingerHeart: "🫰",
  },
  food: {pizza: "🍕", burger: "🍔", fries: "🍟", croissant: "🥐", taco: "🌮", popcorn: "🍿", strawberry: "🍓", orange: "🍊"},
  other: {cigarette: "🚬", sunflower: "🌻", teddy: "🧸", letter: "💌", clover: "🍀", heart: "❤️", star: "⭐", gift: "🎁"},
};

export const gifts = {...giftGroups.sweets, ...giftGroups.drinks, ...giftGroups.gestures, ...giftGroups.food, ...giftGroups.other};
export type Sweet = keyof typeof gifts;
